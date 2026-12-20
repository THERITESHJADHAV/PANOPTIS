"""System diagnostic and storage API routes."""

from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify, request

from backend.database.db import db
from backend.database.models import SystemSnapshot
from backend.diagnostics.system_info import get_system_info, get_pc_health_status
from backend.diagnostics.cpu_monitor import get_cpu_usage, get_cpu_information
from backend.diagnostics.memory_monitor import get_memory_usage
from backend.diagnostics.disk_monitor import get_available_drives, get_disk_usage
from backend.diagnostics.process_monitor import (
    get_running_processes,
    get_process_details,
    get_top_cpu_processes,
    get_top_memory_processes,
)
from backend.diagnostics.file_analyzer import (
    get_largest_folders,
    get_largest_files,
    get_file_type_distribution,
    find_duplicate_files,
)
from backend.diagnostics.startup_monitor import get_startup_apps
from backend.diagnostics.network_monitor import get_network_stats, get_network_interfaces

system_bp = Blueprint("system", __name__, url_prefix="/api")


def _maybe_record_snapshot(cpu_pct: float, mem_pct: float, disk_pct: float) -> None:
    """Persist a SystemSnapshot at most once every 30 seconds."""
    latest = SystemSnapshot.query.order_by(SystemSnapshot.created_at.desc()).first()
    now = datetime.now(timezone.utc)
    if latest and latest.created_at:
        latest_dt = latest.created_at
        if latest_dt.tzinfo is None:
            latest_dt = latest_dt.replace(tzinfo=timezone.utc)
        if now - latest_dt < timedelta(seconds=30):
            return
    snap = SystemSnapshot(cpu_usage=cpu_pct, memory_usage=mem_pct, disk_usage=disk_pct)
    db.session.add(snap)
    db.session.commit()


@system_bp.route("/system/overview", methods=["GET"])
def api_system_overview():
    sys_info = get_system_info()
    cpu = get_cpu_usage()
    memory = get_memory_usage()
    disks = get_disk_usage()

    max_disk_pct = max((d["percent"] for d in disks["drives"]), default=0.0)
    health = get_pc_health_status(cpu["overall_percent"], memory["percent"], max_disk_pct)
    _maybe_record_snapshot(cpu["overall_percent"], memory["percent"], disks["summary"]["percent"])

    return jsonify(
        {
            "system": sys_info,
            "cpu": cpu,
            "memory": memory,
            "disks": disks,
            "health": health,
        }
    )


@system_bp.route("/system/info", methods=["GET"])
def api_system_info():
    return jsonify(get_system_info())


@system_bp.route("/system/cpu", methods=["GET"])
def api_system_cpu():
    return jsonify(
        {
            "usage": get_cpu_usage(),
            "info": get_cpu_information(),
            "top_processes": get_top_cpu_processes(limit=10)["processes"],
        }
    )


@system_bp.route("/system/memory", methods=["GET"])
def api_system_memory():
    return jsonify(
        {
            "memory": get_memory_usage(),
            "top_processes": get_top_memory_processes(limit=10)["processes"],
        }
    )


@system_bp.route("/system/disks", methods=["GET"])
def api_system_disks():
    drive = request.args.get("drive")
    return jsonify(
        {
            "available_drives": get_available_drives(),
            "usage": get_disk_usage(drive=drive),
        }
    )


@system_bp.route("/system/processes", methods=["GET"])
def api_system_processes():
    limit = request.args.get("limit", default=100, type=int)
    search = request.args.get("search", default=None, type=str)
    sort_by = request.args.get("sort_by", default="memory", type=str)
    return jsonify(get_running_processes(limit=limit, search=search, sort_by=sort_by))


@system_bp.route("/system/processes/<int:pid>", methods=["GET"])
def api_process_details(pid: int):
    data = get_process_details(pid)
    status_code = 404 if "error" in data else 200
    return jsonify(data), status_code


@system_bp.route("/system/startup", methods=["GET"])
def api_system_startup():
    return jsonify(get_startup_apps())


@system_bp.route("/system/network", methods=["GET"])
def api_system_network():
    return jsonify(
        {
            "stats": get_network_stats(),
            "interfaces": get_network_interfaces()["interfaces"],
        }
    )


@system_bp.route("/system/snapshots", methods=["GET"])
def api_system_snapshots():
    limit = request.args.get("limit", default=20, type=int)
    limit = max(1, min(limit, 100))
    rows = (
        SystemSnapshot.query.order_by(SystemSnapshot.created_at.desc())
        .limit(limit)
        .all()
    )
    return jsonify({"snapshots": [r.to_dict() for r in reversed(rows)]})


@system_bp.route("/storage/largest-folders", methods=["GET"])
def api_storage_largest_folders():
    path = request.args.get("path")
    limit = request.args.get("limit", default=10, type=int)
    data = get_largest_folders(path=path, limit=limit)
    status = 400 if "error" in data else 200
    return jsonify(data), status


@system_bp.route("/storage/largest-files", methods=["GET"])
def api_storage_largest_files():
    path = request.args.get("path")
    limit = request.args.get("limit", default=10, type=int)
    data = get_largest_files(path=path, limit=limit)
    status = 400 if "error" in data else 200
    return jsonify(data), status


@system_bp.route("/storage/file-types", methods=["GET"])
def api_storage_file_types():
    path = request.args.get("path")
    data = get_file_type_distribution(path=path)
    status = 400 if "error" in data else 200
    return jsonify(data), status


@system_bp.route("/storage/duplicates", methods=["GET"])
def api_storage_duplicates():
    path = request.args.get("path")
    limit = request.args.get("limit", default=20, type=int)
    data = find_duplicate_files(path=path, limit=limit)
    status = 400 if "error" in data else 200
    return jsonify(data), status
