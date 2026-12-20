"""Read-only running process inspection diagnostics."""

import time
import psutil
from backend.utils.helpers import format_bytes


def _collect_process_snapshots(prime_cpu: bool = False) -> list[dict]:
    """Collect a safe, read-only snapshot of accessible running processes."""
    procs = list(
        psutil.process_iter(
            attrs=["pid", "name", "status", "memory_info", "memory_percent", "exe"]
        )
    )

    if prime_cpu:
        for proc in procs:
            try:
                proc.cpu_percent(interval=None)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        time.sleep(0.15)

    results = []
    for proc in procs:
        try:
            info = proc.info
            pid = info.get("pid")
            # Skip Windows System Idle Process (pid 0) from CPU/resource rankings
            if pid == 0:
                continue

            mem_info = info.get("memory_info")
            rss_bytes = mem_info.rss if mem_info else 0
            cpu_pct = proc.cpu_percent(interval=None) if prime_cpu else (proc.cpu_percent(interval=None) or 0.0)

            results.append(
                {
                    "pid": pid,
                    "name": info.get("name") or "Unknown",
                    "status": info.get("status") or "unknown",
                    "cpu_percent": round(float(cpu_pct), 1),
                    "memory_bytes": rss_bytes,
                    "memory_formatted": format_bytes(rss_bytes),
                    "memory_percent": round(float(info.get("memory_percent") or 0.0), 2),
                    "exe": info.get("exe") or None,
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    return results


def get_running_processes(
    limit: int = 100,
    search: str | None = None,
    sort_by: str = "memory",
) -> dict:
    """List running processes with optional name filter and sorting."""
    limit = max(1, min(int(limit), 500))
    processes = _collect_process_snapshots(prime_cpu=True)

    if search:
        term = search.strip().lower()
        processes = [p for p in processes if term in p["name"].lower()]

    sort_key_map = {
        "cpu": lambda p: p["cpu_percent"],
        "memory": lambda p: p["memory_bytes"],
        "name": lambda p: p["name"].lower(),
        "pid": lambda p: p["pid"],
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map["memory"])
    reverse = sort_by not in ("name", "pid")
    processes.sort(key=key_fn, reverse=reverse)

    return {
        "total_count": len(processes),
        "returned_count": min(limit, len(processes)),
        "processes": processes[:limit],
    }


def get_top_cpu_processes(limit: int = 10) -> dict:
    """Return the top CPU-consuming processes."""
    limit = max(1, min(int(limit), 50))
    processes = _collect_process_snapshots(prime_cpu=True)
    processes.sort(key=lambda p: p["cpu_percent"], reverse=True)
    return {
        "count": min(limit, len(processes)),
        "processes": processes[:limit],
    }


def get_top_memory_processes(limit: int = 10) -> dict:
    """Return the top memory-consuming processes."""
    limit = max(1, min(int(limit), 50))
    processes = _collect_process_snapshots(prime_cpu=False)
    processes.sort(key=lambda p: p["memory_bytes"], reverse=True)
    return {
        "count": min(limit, len(processes)),
        "processes": processes[:limit],
    }


def get_process_details(pid: int) -> dict:
    """Inspect detailed read-only metadata for a single process by PID."""
    try:
        pid_int = int(pid)
    except (TypeError, ValueError):
        return {"error": f"Invalid PID: {pid}"}

    try:
        proc = psutil.Process(pid_int)
        with proc.oneshot():
            mem = proc.memory_info()
            try:
                exe_path = proc.exe()
            except (psutil.AccessDenied, OSError):
                exe_path = None
            try:
                num_threads = proc.num_threads()
            except (psutil.AccessDenied, OSError):
                num_threads = None
            try:
                username = proc.username()
            except (psutil.AccessDenied, OSError):
                username = None

            return {
                "pid": proc.pid,
                "name": proc.name(),
                "status": proc.status(),
                "cpu_percent": round(proc.cpu_percent(interval=0.1), 1),
                "memory_bytes": mem.rss,
                "memory_formatted": format_bytes(mem.rss),
                "memory_percent": round(proc.memory_percent(), 2),
                "num_threads": num_threads,
                "exe": exe_path,
                "username": username,
            }
    except psutil.NoSuchProcess:
        return {"error": f"Process with PID {pid_int} was not found."}
    except psutil.AccessDenied:
        return {"error": f"Access denied when inspecting PID {pid_int}."}
