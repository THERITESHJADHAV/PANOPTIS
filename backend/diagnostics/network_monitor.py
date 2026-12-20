"""Read-only network interface and traffic statistics diagnostics."""

import socket
import psutil
from backend.utils.helpers import format_bytes


def get_network_stats() -> dict:
    """Return cumulative network I/O byte and packet counters."""
    counters = psutil.net_io_counters()
    if counters is None:
        return {"error": "Network statistics unavailable."}

    return {
        "bytes_sent": counters.bytes_sent,
        "bytes_recv": counters.bytes_recv,
        "bytes_sent_formatted": format_bytes(counters.bytes_sent),
        "bytes_recv_formatted": format_bytes(counters.bytes_recv),
        "packets_sent": counters.packets_sent,
        "packets_recv": counters.packets_recv,
        "errin": counters.errin,
        "errout": counters.errout,
        "dropin": counters.dropin,
        "dropout": counters.dropout,
    }


def get_network_interfaces() -> dict:
    """Return network interface status, speed, and IP/MAC addresses (no packet inspection)."""
    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    interfaces = []

    for name, addr_list in addrs.items():
        if_stat = stats.get(name)
        ipv4 = []
        ipv6 = []
        mac = None

        for addr in addr_list:
            if addr.family == socket.AF_INET:
                ipv4.append(addr.address)
            elif addr.family == socket.AF_INET6:
                ipv6.append(addr.address)
            elif hasattr(psutil, "AF_LINK") and addr.family == psutil.AF_LINK:
                mac = addr.address

        interfaces.append(
            {
                "name": name,
                "is_up": bool(if_stat.isup) if if_stat else False,
                "speed_mbps": if_stat.speed if if_stat and if_stat.speed > 0 else None,
                "mtu": if_stat.mtu if if_stat else None,
                "ipv4": ipv4,
                "ipv6": ipv6,
                "mac": mac,
            }
        )

    return {
        "count": len(interfaces),
        "interfaces": interfaces,
    }
