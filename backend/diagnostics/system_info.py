"""System overview and explainable PC health status diagnostics."""

import platform
import time
import psutil
from backend.utils.helpers import format_bytes, format_uptime


def get_system_info() -> dict:
    """Collect general computer, OS, processor, memory, uptime, and battery info."""
    uname = platform.uname()
    vm = psutil.virtual_memory()
    boot_time = psutil.boot_time()
    uptime_seconds = max(0, time.time() - boot_time)

    # Battery info (available on laptops / UPS-backed systems)
    battery_info = None
    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            battery_info = {
                "percent": round(battery.percent, 1),
                "power_plugged": bool(battery.power_plugged),
                "secsleft": battery.secsleft if battery.secsleft not in (-1, -2) else None,
            }
    except (NotImplementedError, AttributeError, OSError):
        battery_info = None

    return {
        "computer_name": uname.node or platform.node(),
        "os_name": uname.system,
        "os_release": uname.release,
        "os_version": uname.version,
        "architecture": uname.machine,
        "processor": uname.processor or platform.processor() or "Unavailable",
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(logical=True),
        "total_ram_bytes": vm.total,
        "total_ram_formatted": format_bytes(vm.total),
        "boot_time_epoch": boot_time,
        "uptime_seconds": int(uptime_seconds),
        "uptime_formatted": format_uptime(uptime_seconds),
        "battery": battery_info,
    }


def get_pc_health_status(
    cpu_percent: float,
    memory_percent: float,
    max_disk_percent: float,
) -> dict:
    """Calculate an explainable, rule-based PC health indicator.

    This is strictly an informational indicator derived from measured thresholds,
    not a professional hardware diagnosis.
    """
    categories = {}

    if cpu_percent >= 90:
        categories["cpu"] = {"status": "High Load", "level": "critical", "value": cpu_percent}
    elif cpu_percent >= 75:
        categories["cpu"] = {"status": "Elevated", "level": "warning", "value": cpu_percent}
    else:
        categories["cpu"] = {"status": "Normal", "level": "good", "value": cpu_percent}

    if memory_percent >= 90:
        categories["memory"] = {"status": "High Pressure", "level": "critical", "value": memory_percent}
    elif memory_percent >= 80:
        categories["memory"] = {"status": "Elevated", "level": "warning", "value": memory_percent}
    else:
        categories["memory"] = {"status": "Normal", "level": "good", "value": memory_percent}

    if max_disk_percent >= 90:
        categories["storage"] = {"status": "Low Space", "level": "critical", "value": max_disk_percent}
    elif max_disk_percent >= 80:
        categories["storage"] = {"status": "Filling Up", "level": "warning", "value": max_disk_percent}
    else:
        categories["storage"] = {"status": "Healthy", "level": "good", "value": max_disk_percent}

    categories["availability"] = {"status": "Online (Read-Only)", "level": "good"}

    levels = [c["level"] for c in categories.values()]
    if "critical" in levels:
        overall = "Needs Attention"
        overall_level = "critical"
    elif "warning" in levels:
        overall = "Moderate Load"
        overall_level = "warning"
    else:
        overall = "Good"
        overall_level = "good"

    return {
        "overall_status": overall,
        "overall_level": overall_level,
        "disclaimer": (
            "Informational indicator based on current CPU, memory, and disk thresholds; "
            "not a professional hardware diagnosis."
        ),
        "categories": categories,
    }
