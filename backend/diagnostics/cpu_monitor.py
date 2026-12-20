"""CPU utilization and processor information diagnostics."""

import platform
import psutil


def get_cpu_usage() -> dict:
    """Return current overall and per-core CPU utilization percentages."""
    per_core = psutil.cpu_percent(interval=0.2, percpu=True)
    overall = round(sum(per_core) / len(per_core), 1) if per_core else psutil.cpu_percent(interval=0.2)
    return {
        "overall_percent": round(overall, 1),
        "per_core_percent": [round(val, 1) for val in per_core],
        "core_count_logical": psutil.cpu_count(logical=True),
    }


def get_cpu_information() -> dict:
    """Return processor hardware details and frequency when available."""
    freq_info = None
    try:
        freq = psutil.cpu_freq()
        if freq is not None:
            freq_info = {
                "current_mhz": round(freq.current, 1) if freq.current else None,
                "min_mhz": round(freq.min, 1) if freq.min else None,
                "max_mhz": round(freq.max, 1) if freq.max else None,
            }
    except (NotImplementedError, AttributeError, OSError):
        freq_info = None

    return {
        "processor": platform.processor() or platform.uname().processor or "Unavailable",
        "architecture": platform.machine(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "frequency": freq_info,
    }
