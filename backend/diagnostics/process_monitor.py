"""Read-only running process inspection diagnostics."""

import psutil
from backend.utils.helpers import format_bytes


def collect_fast_process_snapshot(proc_cache: dict[int, psutil.Process] | None = None) -> list[dict]:
    """Collect a fast snapshot of running processes.

    Avoids slow per-process Windows calls ('exe', 'status', 'memory_percent')
    in bulk enumeration and computes memory_percent directly from total RAM.
    """
    active_pids: set[int] = set()
    results: list[dict] = []
    total_ram = psutil.virtual_memory().total or 1

    for proc in psutil.process_iter(attrs=["pid", "name", "memory_info"]):
        try:
            info = proc.info
            pid = info.get("pid")
            if pid is None or pid == 0:
                continue
            active_pids.add(pid)

            if proc_cache is not None:
                cached_proc = proc_cache.get(pid)
                if cached_proc is None:
                    proc.cpu_percent(interval=None)
                    proc_cache[pid] = proc
                    cpu_pct = 0.0
                else:
                    cpu_pct = cached_proc.cpu_percent(interval=None)
            else:
                cpu_pct = proc.cpu_percent(interval=None)

            mem_info = info.get("memory_info")
            rss_bytes = mem_info.rss if mem_info else 0
            mem_pct = round((rss_bytes / total_ram) * 100.0, 2)

            results.append(
                {
                    "pid": pid,
                    "name": info.get("name") or "Unknown",
                    "status": "running",
                    "cpu_percent": round(float(cpu_pct or 0.0), 1),
                    "memory_bytes": rss_bytes,
                    "memory_formatted": format_bytes(rss_bytes),
                    "memory_percent": mem_pct,
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    if proc_cache is not None:
        stale_pids = [pid for pid in proc_cache if pid not in active_pids]
        for pid in stale_pids:
            proc_cache.pop(pid, None)

    return results


def filter_and_sort_processes(
    processes: list[dict],
    limit: int = 100,
    search: str | None = None,
    sort_by: str = "memory",
) -> dict:
    """Filter, sort, and slice an already-collected process list."""
    limit = max(1, min(int(limit), 500))
    filtered = processes

    if search:
        term = search.strip().lower()
        filtered = [p for p in processes if term in p["name"].lower()]

    sort_key_map = {
        "cpu": lambda p: p["cpu_percent"],
        "memory": lambda p: p["memory_bytes"],
        "name": lambda p: p["name"].lower(),
        "pid": lambda p: p["pid"],
    }
    key_fn = sort_key_map.get(sort_by, sort_key_map["memory"])
    reverse = sort_by not in ("name", "pid")
    ordered = sorted(filtered, key=key_fn, reverse=reverse)

    return {
        "total_count": len(ordered),
        "returned_count": min(limit, len(ordered)),
        "processes": ordered[:limit],
    }


def get_running_processes(
    limit: int = 100,
    search: str | None = None,
    sort_by: str = "memory",
) -> dict:
    """List running processes with optional name filter and sorting."""
    processes = collect_fast_process_snapshot()
    return filter_and_sort_processes(processes, limit=limit, search=search, sort_by=sort_by)


def get_top_cpu_processes(limit: int = 10) -> dict:
    """Return the top CPU-consuming processes."""
    limit = max(1, min(int(limit), 50))
    res = filter_and_sort_processes(collect_fast_process_snapshot(), limit=limit, sort_by="cpu")
    return {"count": res["returned_count"], "processes": res["processes"]}


def get_top_memory_processes(limit: int = 10) -> dict:
    """Return the top memory-consuming processes."""
    limit = max(1, min(int(limit), 50))
    res = filter_and_sort_processes(collect_fast_process_snapshot(), limit=limit, sort_by="memory")
    return {"count": res["returned_count"], "processes": res["processes"]}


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
                "cpu_percent": round(proc.cpu_percent(interval=0.05), 1),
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
