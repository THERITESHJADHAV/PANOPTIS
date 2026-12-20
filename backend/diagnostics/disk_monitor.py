"""Disk partition and storage capacity diagnostics."""

import psutil
from backend.utils.helpers import format_bytes


def get_available_drives() -> list[dict]:
    """Return a list of accessible mounted drives/partitions."""
    drives = []
    for part in psutil.disk_partitions(all=False):
        # Skip optical drives or unmounted partitions with no fstype if inaccessible
        try:
            usage = psutil.disk_usage(part.mountpoint)
            drives.append(
                {
                    "device": part.device,
                    "mountpoint": part.mountpoint,
                    "fstype": part.fstype or "Unknown",
                    "opts": part.opts,
                    "total_bytes": usage.total,
                    "total_formatted": format_bytes(usage.total),
                    "percent_used": round(usage.percent, 1),
                }
            )
        except (PermissionError, OSError):
            continue
    return drives


def get_disk_usage(drive: str | None = None) -> dict:
    """Return detailed usage statistics for all drives or a specific drive."""
    drives_data = []
    total_all = 0
    used_all = 0
    free_all = 0

    for part in psutil.disk_partitions(all=False):
        if drive:
            target = drive.strip().rstrip("\\/").lower()
            mount_norm = part.mountpoint.rstrip("\\/").lower()
            dev_norm = part.device.rstrip("\\/").lower()
            if target not in (mount_norm, dev_norm):
                continue

        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue

        total_all += usage.total
        used_all += usage.used
        free_all += usage.free

        drives_data.append(
            {
                "device": part.device,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype or "Unknown",
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
                "percent": round(usage.percent, 1),
                "total_formatted": format_bytes(usage.total),
                "used_formatted": format_bytes(usage.used),
                "free_formatted": format_bytes(usage.free),
            }
        )

    overall_percent = round((used_all / total_all) * 100, 1) if total_all > 0 else 0.0

    return {
        "drives": drives_data,
        "summary": {
            "drive_count": len(drives_data),
            "total_bytes": total_all,
            "used_bytes": used_all,
            "free_bytes": free_all,
            "percent": overall_percent,
            "total_formatted": format_bytes(total_all),
            "used_formatted": format_bytes(used_all),
            "free_formatted": format_bytes(free_all),
        },
    }
