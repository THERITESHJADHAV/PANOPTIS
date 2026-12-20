"""Automated tests for PANOPTIS Phase 2 diagnostic modules."""

import os
from pathlib import Path
import pytest

from backend.diagnostics.system_info import get_system_info, get_pc_health_status
from backend.diagnostics.cpu_monitor import get_cpu_usage, get_cpu_information
from backend.diagnostics.memory_monitor import get_memory_usage
from backend.diagnostics.disk_monitor import get_available_drives, get_disk_usage
from backend.diagnostics.process_monitor import (
    get_running_processes,
    get_top_cpu_processes,
    get_top_memory_processes,
    get_process_details,
)
from backend.diagnostics.file_analyzer import (
    get_largest_folders,
    get_largest_files,
    get_file_type_distribution,
    find_duplicate_files,
)
from backend.diagnostics.startup_monitor import get_startup_apps
from backend.diagnostics.network_monitor import get_network_stats, get_network_interfaces


def test_system_info_and_health():
    info = get_system_info()
    assert info["computer_name"]
    assert info["os_name"]
    assert info["total_ram_bytes"] > 0
    assert info["uptime_seconds"] >= 0

    health = get_pc_health_status(cpu_percent=25.0, memory_percent=50.0, max_disk_percent=60.0)
    assert health["overall_status"] == "Good"
    assert "not a professional hardware diagnosis" in health["disclaimer"]


def test_cpu_diagnostics():
    usage = get_cpu_usage()
    assert 0.0 <= usage["overall_percent"] <= 100.0
    assert usage["core_count_logical"] >= 1

    info = get_cpu_information()
    assert info["logical_cores"] >= 1


def test_memory_diagnostics():
    mem = get_memory_usage()
    assert mem["total_bytes"] > 0
    assert 0.0 <= mem["percent"] <= 100.0


def test_disk_diagnostics():
    drives = get_available_drives()
    assert len(drives) >= 1
    usage = get_disk_usage()
    assert usage["summary"]["drive_count"] >= 1
    assert usage["summary"]["total_bytes"] > 0


def test_process_diagnostics():
    procs = get_running_processes(limit=10)
    assert procs["returned_count"] > 0
    first_pid = procs["processes"][0]["pid"]

    details = get_process_details(first_pid)
    assert "pid" in details or "error" in details

    top_cpu = get_top_cpu_processes(limit=5)
    assert len(top_cpu["processes"]) <= 5

    top_mem = get_top_memory_processes(limit=5)
    assert len(top_mem["processes"]) <= 5


def test_file_analyzer_on_temp_dir(tmp_path: Path):
    sub1 = tmp_path / "docs"
    sub2 = tmp_path / "media"
    sub1.mkdir()
    sub2.mkdir()

    (sub1 / "report.txt").write_bytes(b"A" * 1024)
    (sub1 / "report_copy.txt").write_bytes(b"A" * 1024)  # Duplicate
    (sub2 / "video.mp4").write_bytes(b"B" * 4096)

    folders = get_largest_folders(str(tmp_path), limit=5)
    assert "error" not in folders
    assert folders["folders"][0]["name"] == "media"
    assert folders["folders"][0]["size_bytes"] == 4096

    files = get_largest_files(str(tmp_path), limit=5)
    assert files["files"][0]["name"] == "video.mp4"

    dist = get_file_type_distribution(str(tmp_path))
    assert dist["total_files"] == 3
    assert dist["total_size_bytes"] == 6144

    dups = find_duplicate_files(str(tmp_path), limit=5)
    assert dups["total_groups"] == 1
    assert dups["duplicate_groups"][0]["count"] == 2
    assert dups["total_wasted_bytes"] == 1024


def test_file_analyzer_rejects_invalid_path():
    res = get_largest_files("Z:\\nonexistent_panoptis_path_12345")
    assert "error" in res
    assert res["files"] == []


def test_startup_and_network():
    startup = get_startup_apps()
    assert "entries" in startup
    assert isinstance(startup["total_count"], int)

    net_stats = get_network_stats()
    assert "bytes_sent" in net_stats
    assert "bytes_recv" in net_stats

    net_ifaces = get_network_interfaces()
    assert net_ifaces["count"] >= 1
