"""System RAM and swap memory diagnostics."""

import psutil
from backend.utils.helpers import format_bytes


def get_memory_usage() -> dict:
    """Return current physical RAM and swap memory utilization."""
    vm = psutil.virtual_memory()

    swap_info = None
    try:
        swap = psutil.swap_memory()
        swap_info = {
            "total_bytes": swap.total,
            "used_bytes": swap.used,
            "free_bytes": swap.free,
            "percent": round(swap.percent, 1),
            "total_formatted": format_bytes(swap.total),
            "used_formatted": format_bytes(swap.used),
            "free_formatted": format_bytes(swap.free),
        }
    except (NotImplementedError, OSError):
        swap_info = None

    return {
        "total_bytes": vm.total,
        "available_bytes": vm.available,
        "used_bytes": vm.used,
        "percent": round(vm.percent, 1),
        "total_formatted": format_bytes(vm.total),
        "available_formatted": format_bytes(vm.available),
        "used_formatted": format_bytes(vm.used),
        "swap": swap_info,
    }
