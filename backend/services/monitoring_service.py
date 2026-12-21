"""Shared background system monitoring service for PANOPTIS."""

import atexit
import os
import threading
import time
from collections import deque
import psutil

from backend.services.cache_service import CacheService
from backend.diagnostics.system_info import get_system_info
from backend.diagnostics.cpu_monitor import get_cpu_information
from backend.diagnostics.memory_monitor import get_memory_usage
from backend.diagnostics.disk_monitor import get_available_drives, get_disk_usage
from backend.diagnostics.process_monitor import collect_fast_process_snapshot
from backend.diagnostics.startup_monitor import get_startup_apps
from backend.diagnostics.network_monitor import get_network_stats, get_network_interfaces


# Cache TTLs (seconds) matching refresh intervals
CACHE_TTLS = {
    "cpu": 2.0,
    "memory": 2.0,
    "processes": 3.0,
    "network_stats": 2.0,
    "network_interfaces": 15.0,
    "disks": 12.0,
    "battery": 20.0,
    "startup_apps": 65.0,
    "system_info": 3600.0,
    "cpu_info": 3600.0,
}


class MonitoringService:
    """Single lightweight background thread collecting live PC metrics into CacheService."""

    def __init__(self):
        self.cache = CacheService()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc_thread: threading.Thread | None = None
        self._start_lock = threading.Lock()
        self._proc_cache: dict[int, psutil.Process] = {}
        self._history_lock = threading.Lock()
        self._history_buffer: deque[dict] = deque(maxlen=60)
        self._prev_disk_io = None
        self._prev_disk_ts = None
        self._prev_net_io = None
        self._prev_net_ts = None

    def start(self) -> None:
        """Start the background monitoring loops once (safe across repeated calls)."""
        with self._start_lock:
            if self._thread is not None and self._thread.is_alive():
                return

            # Prime fast baseline metrics immediately so first request is instant
            psutil.cpu_percent(interval=None, percpu=True)
            self._collect_system_info()
            self._collect_cpu_info()
            self._collect_memory()
            self._collect_disks()
            self._collect_network_stats()
            self._collect_battery()
            self._collect_cpu()

            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="panoptis-monitor",
                daemon=True,
            )
            self._proc_thread = threading.Thread(
                target=self._run_process_loop,
                name="panoptis-proc-monitor",
                daemon=True,
            )
            self._thread.start()
            self._proc_thread.start()

    def stop(self) -> None:
        """Signal the background monitoring threads to exit cleanly."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        if self._proc_thread is not None and self._proc_thread.is_alive():
            self._proc_thread.join(timeout=2.0)

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _collect_system_info(self) -> None:
        try:
            self.cache.set("system_info", get_system_info())
        except Exception as exc:
            self.cache.set_error("system_info", str(exc))

    def _collect_cpu_info(self) -> None:
        try:
            self.cache.set("cpu_info", get_cpu_information())
        except Exception as exc:
            self.cache.set_error("cpu_info", str(exc))

    def _collect_cpu(self) -> None:
        try:
            per_core = psutil.cpu_percent(interval=None, percpu=True)
            overall = round(sum(per_core) / len(per_core), 1) if per_core else 0.0
            self.cache.set(
                "cpu",
                {
                    "overall_percent": round(overall, 1),
                    "per_core_percent": [round(v, 1) for v in per_core],
                    "core_count_logical": psutil.cpu_count(logical=True),
                },
            )
        except Exception as exc:
            self.cache.set_error("cpu", str(exc))

    def _collect_memory(self) -> None:
        try:
            self.cache.set("memory", get_memory_usage())
        except Exception as exc:
            self.cache.set_error("memory", str(exc))

    def _collect_processes(self) -> None:
        try:
            procs = collect_fast_process_snapshot(self._proc_cache)
            self.cache.set("processes", procs)
        except Exception as exc:
            self.cache.set_error("processes", str(exc))

    def _collect_network_stats(self) -> None:
        try:
            stats = get_network_stats()
            now = time.monotonic()
            net_mbps = 0.0
            if "bytes_sent" in stats and "bytes_recv" in stats:
                total_bytes = stats["bytes_sent"] + stats["bytes_recv"]
                if self._prev_net_io is not None and self._prev_net_ts is not None:
                    dt = max(0.1, now - self._prev_net_ts)
                    delta = max(0, total_bytes - self._prev_net_io)
                    net_mbps = round((delta * 8.0) / (dt * 1_000_000.0), 2)
                self._prev_net_io = total_bytes
                self._prev_net_ts = now
            stats["throughput_mbps"] = net_mbps
            self.cache.set("network_stats", stats)
        except Exception as exc:
            self.cache.set_error("network_stats", str(exc))

    def _collect_disk_io(self) -> None:
        try:
            counters = psutil.disk_io_counters()
            now = time.monotonic()
            if counters is None:
                self.cache.set("disk_io", None)
                return
            read_mb_s = 0.0
            write_mb_s = 0.0
            total_mb_s = 0.0
            total_bytes = counters.read_bytes + counters.write_bytes
            if self._prev_disk_io is not None and self._prev_disk_ts is not None:
                dt = max(0.1, now - self._prev_disk_ts)
                read_delta = max(0, counters.read_bytes - self._prev_disk_io[0])
                write_delta = max(0, counters.write_bytes - self._prev_disk_io[1])
                read_mb_s = round(read_delta / (dt * 1024 * 1024), 2)
                write_mb_s = round(write_delta / (dt * 1024 * 1024), 2)
                total_mb_s = round((read_delta + write_delta) / (dt * 1024 * 1024), 2)
            self._prev_disk_io = (counters.read_bytes, counters.write_bytes)
            self._prev_disk_ts = now
            self.cache.set(
                "disk_io",
                {
                    "read_mb_s": read_mb_s,
                    "write_mb_s": write_mb_s,
                    "total_mb_s": total_mb_s,
                    "read_count": counters.read_count,
                    "write_count": counters.write_count,
                },
            )
        except (NotImplementedError, OSError):
            self.cache.set("disk_io", None)
        except Exception as exc:
            self.cache.set_error("disk_io", str(exc))

    def _record_history_sample(self) -> None:
        cpu = (self.cache.get("cpu") or {}).get("data") or {}
        mem = (self.cache.get("memory") or {}).get("data") or {}
        dio = (self.cache.get("disk_io") or {}).get("data") or {}
        net = (self.cache.get("network_stats") or {}).get("data") or {}
        sample = {
            "ts": time.time(),
            "cpu_percent": cpu.get("overall_percent"),
            "memory_percent": mem.get("percent"),
            "disk_io_mb_s": dio.get("total_mb_s") if isinstance(dio, dict) else None,
            "net_mbps": net.get("throughput_mbps") if isinstance(net, dict) else None,
        }
        with self._history_lock:
            self._history_buffer.append(sample)

    def _collect_network_interfaces(self) -> None:
        try:
            self.cache.set("network_interfaces", get_network_interfaces())
        except Exception as exc:
            self.cache.set_error("network_interfaces", str(exc))

    def _collect_disks(self) -> None:
        try:
            self.cache.set(
                "disks",
                {
                    "available_drives": get_available_drives(),
                    "usage": get_disk_usage(),
                },
            )
        except Exception as exc:
            self.cache.set_error("disks", str(exc))

    def _collect_battery(self) -> None:
        try:
            battery = psutil.sensors_battery()
            data = None
            if battery is not None:
                data = {
                    "percent": round(battery.percent, 1),
                    "power_plugged": bool(battery.power_plugged),
                    "secsleft": battery.secsleft if battery.secsleft not in (-1, -2) else None,
                }
            self.cache.set("battery", data)
        except (NotImplementedError, AttributeError, OSError):
            self.cache.set("battery", None)
        except Exception as exc:
            self.cache.set_error("battery", str(exc))

    def _collect_startup_apps(self) -> None:
        try:
            self.cache.set("startup_apps", get_startup_apps())
        except Exception as exc:
            self.cache.set_error("startup_apps", str(exc))

    def _run_process_loop(self) -> None:
        """Dedicated background loop for process enumeration so 1s CPU/RAM never stalls."""
        while not self._stop_event.is_set():
            self._collect_processes()
            self._stop_event.wait(2.5)

    def _run_loop(self) -> None:
        """Main 1-second tick loop scheduling fast collectors at their configured intervals."""
        last_runs = {
            "cpu": 0.0,
            "memory": 0.0,
            "network_stats": 0.0,
            "disks": 0.0,
            "network_interfaces": 0.0,
            "battery": 0.0,
            "startup_apps": 0.0,
        }

        while not self._stop_event.is_set():
            now = time.monotonic()

            if now - last_runs["cpu"] >= 1.0:
                self._collect_cpu()
                last_runs["cpu"] = now

            if now - last_runs["memory"] >= 1.0:
                self._collect_memory()
                last_runs["memory"] = now

            if now - last_runs["network_stats"] >= 1.0:
                self._collect_network_stats()
                self._collect_disk_io()
                self._record_history_sample()
                last_runs["network_stats"] = now

            if now - last_runs["disks"] >= 10.0:
                self._collect_disks()
                last_runs["disks"] = now

            if now - last_runs["network_interfaces"] >= 10.0:
                self._collect_network_interfaces()
                last_runs["network_interfaces"] = now

            if now - last_runs["battery"] >= 15.0:
                self._collect_battery()
                last_runs["battery"] = now

            if now - last_runs["startup_apps"] >= 60.0:
                self._collect_startup_apps()
                last_runs["startup_apps"] = now

            self._stop_event.wait(1.0)

    # --- Fast cache-backed getters for routes & AI tools ---

    def get_cpu(self) -> dict:
        return self.cache.get_or_compute("cpu", CACHE_TTLS["cpu"], lambda: self.cache.get("cpu")["data"] if self.cache.get("cpu") else {})

    def get_cpu_info(self) -> dict:
        return self.cache.get_or_compute("cpu_info", CACHE_TTLS["cpu_info"], get_cpu_information)

    def get_memory(self) -> dict:
        return self.cache.get_or_compute("memory", CACHE_TTLS["memory"], get_memory_usage)

    def get_system_info(self) -> dict:
        return self.cache.get_or_compute("system_info", CACHE_TTLS["system_info"], get_system_info)

    def get_disks(self) -> dict:
        return self.cache.get_or_compute(
            "disks",
            CACHE_TTLS["disks"],
            lambda: {"available_drives": get_available_drives(), "usage": get_disk_usage()},
        )

    def get_processes(self) -> dict:
        """Return latest cached process snapshot immediately without blocking HTTP requests."""
        cached = self.cache.get("processes", max_age_seconds=CACHE_TTLS["processes"])
        if cached is not None and cached["data"] is not None:
            return cached
        # Background thread is still completing the very first enumeration
        return {
            "data": [],
            "collected_at": None,
            "collected_at_iso": None,
            "age_seconds": None,
            "is_stale": True,
            "refreshing": True,
            "error": None,
        }

    def get_network_stats(self) -> dict:
        return self.cache.get_or_compute("network_stats", CACHE_TTLS["network_stats"], get_network_stats)

    def get_network_interfaces(self) -> dict:
        return self.cache.get_or_compute("network_interfaces", CACHE_TTLS["network_interfaces"], get_network_interfaces)

    def get_startup_apps(self) -> dict:
        return self.cache.get_or_compute("startup_apps", CACHE_TTLS["startup_apps"], get_startup_apps)

    def get_battery(self) -> dict:
        entry = self.cache.get("battery", max_age_seconds=CACHE_TTLS["battery"])
        if entry is not None:
            return entry
        self._collect_battery()
        return self.cache.get("battery", max_age_seconds=CACHE_TTLS["battery"]) or {"data": None, "is_stale": True}

    def get_disk_io(self) -> dict:
        entry = self.cache.get("disk_io", max_age_seconds=3.0)
        if entry is not None:
            return entry
        self._collect_disk_io()
        return self.cache.get("disk_io", max_age_seconds=3.0) or {"data": None, "is_stale": True}

    def get_recent_history(self, window_seconds: int = 60) -> list[dict]:
        cutoff = time.time() - window_seconds
        with self._history_lock:
            return [s for s in self._history_buffer if s["ts"] >= cutoff]

    def get_self_overhead(self) -> dict:
        """Report memory and CPU usage of the PANOPTIS process itself."""
        try:
            proc = psutil.Process(os.getpid())
            mem = proc.memory_info()
            return {
                "pid": proc.pid,
                "rss_mb": round(mem.rss / (1024 * 1024), 2),
                "num_threads": proc.num_threads(),
                "monitor_alive": self.is_running(),
            }
        except (psutil.NoSuchProcess, OSError):
            return {"monitor_alive": self.is_running()}


# Shared singleton instance
monitoring_service = MonitoringService()
atexit.register(monitoring_service.stop)
