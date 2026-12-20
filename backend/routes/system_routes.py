"""System diagnostic and storage API routes backed by shared monitoring & scan services."""

import time
from flask import Blueprint, jsonify, request

from backend.database.db import db
from backend.database.models import SystemSnapshot
from backend.diagnostics.system_info import get_pc_health_status
from backend.diagnostics.process_monitor import (
    filter_and_sort_processes,
    get_process_details,
)
from backend.diagnostics.disk_monitor import get_disk_usage
from backend.services.monitoring_service import monitoring_service
from backend.services.scan_service import scan_service

system_bp = Blueprint("system", __name__, url_prefix="/api")

MAX_SNAPSHOT_ROWS = 500
_last_snapshot_monotonic = 0.0


def _maybe_record_snapshot(cpu_pct: float, mem_pct: float, disk_pct: float) -> None:
    """Persist a SystemSnapshot at most once every 60 seconds with zero DB queries in between."""
    global _last_snapshot_monotonic
    now = time.monotonic()
    if _last_snapshot_monotonic and (now - _last_snapshot_monotonic) < 60.0:
        return
    _last_snapshot_monotonic = now

    snap = SystemSnapshot(cpu_usage=cpu_pct, memory_usage=mem_pct, disk_usage=disk_pct)
    db.session.add(snap)
    db.session.commit()

    # Enforce snapshot retention policy
    total = SystemSnapshot.query.count()
    if total > MAX_SNAPSHOT_ROWS:
        excess = total - MAX_SNAPSHOT_ROWS
        old_rows = (
            SystemSnapshot.query.order_by(SystemSnapshot.created_at.asc())
            .limit(excess)
            .all()
        )
        for row in old_rows:
            db.session.delete(row)
        db.session.commit()


def _build_dashboard_payload() -> dict:
    """Assemble lightweight dashboard snapshot from the shared in-memory monitoring cache."""
    sys_entry = monitoring_service.get_system_info()
    cpu_entry = monitoring_service.get_cpu()
    mem_entry = monitoring_service.get_memory()
    disk_entry = monitoring_service.get_disks()
    battery_entry = monitoring_service.get_battery()

    sys_info = dict(sys_entry["data"] or {})
    if battery_entry and battery_entry.get("data") is not None:
        sys_info["battery"] = battery_entry["data"]

    cpu = cpu_entry["data"] or {"overall_percent": 0.0, "per_core_percent": [], "core_count_logical": 0}
    memory = mem_entry["data"] or {"percent": 0.0, "used_formatted": "0 B", "total_formatted": "0 B"}
    disks_usage = (disk_entry["data"] or {}).get("usage") or {"drives": [], "summary": {"percent": 0.0, "free_formatted": "0 B", "total_formatted": "0 B"}}

    max_disk_pct = max((d["percent"] for d in disks_usage.get("drives", [])), default=0.0)
    health = get_pc_health_status(cpu["overall_percent"], memory["percent"], max_disk_pct)

    _maybe_record_snapshot(
        cpu["overall_percent"],
        memory["percent"],
        disks_usage["summary"]["percent"],
    )

    return {
        "system": sys_info,
        "cpu": cpu,
        "memory": memory,
        "disks": disks_usage,
        "health": health,
        "cache_meta": {
            "collected_at_iso": cpu_entry["collected_at_iso"],
            "age_seconds": cpu_entry["age_seconds"],
            "is_stale": cpu_entry["is_stale"] or mem_entry["is_stale"],
            "refreshing": cpu_entry["refreshing"] or mem_entry["refreshing"],
        },
    }


@system_bp.route("/dashboard/snapshot", methods=["GET"])
def api_dashboard_snapshot():
    """Combined lightweight dashboard snapshot from shared monitoring cache."""
    return jsonify(_build_dashboard_payload())


@system_bp.route("/system/overview", methods=["GET"])
def api_system_overview():
    return jsonify(_build_dashboard_payload())


@system_bp.route("/system/info", methods=["GET"])
def api_system_info():
    entry = monitoring_service.get_system_info()
    data = dict(entry["data"] or {})
    data["cache_meta"] = {
        "collected_at_iso": entry["collected_at_iso"],
        "age_seconds": entry["age_seconds"],
        "is_stale": entry["is_stale"],
    }
    return jsonify(data)


@system_bp.route("/system/cpu", methods=["GET"])
def api_system_cpu():
    cpu_entry = monitoring_service.get_cpu()
    info_entry = monitoring_service.get_cpu_info()
    proc_entry = monitoring_service.get_processes()
    top_cpu = filter_and_sort_processes(proc_entry["data"] or [], limit=10, sort_by="cpu")

    return jsonify(
        {
            "usage": cpu_entry["data"],
            "info": info_entry["data"],
            "top_processes": top_cpu["processes"],
            "cache_meta": {
                "collected_at_iso": cpu_entry["collected_at_iso"],
                "age_seconds": cpu_entry["age_seconds"],
                "is_stale": cpu_entry["is_stale"],
            },
        }
    )


@system_bp.route("/system/memory", methods=["GET"])
def api_system_memory():
    mem_entry = monitoring_service.get_memory()
    proc_entry = monitoring_service.get_processes()
    top_mem = filter_and_sort_processes(proc_entry["data"] or [], limit=10, sort_by="memory")

    return jsonify(
        {
            "memory": mem_entry["data"],
            "top_processes": top_mem["processes"],
            "cache_meta": {
                "collected_at_iso": mem_entry["collected_at_iso"],
                "age_seconds": mem_entry["age_seconds"],
                "is_stale": mem_entry["is_stale"],
            },
        }
    )


@system_bp.route("/system/disks", methods=["GET"])
def api_system_disks():
    drive = request.args.get("drive")
    disk_entry = monitoring_service.get_disks()
    data = disk_entry["data"] or {"available_drives": [], "usage": {"drives": [], "summary": {}}}
    usage = get_disk_usage(drive=drive) if drive else data["usage"]

    return jsonify(
        {
            "available_drives": data["available_drives"],
            "usage": usage,
            "cache_meta": {
                "collected_at_iso": disk_entry["collected_at_iso"],
                "age_seconds": disk_entry["age_seconds"],
                "is_stale": disk_entry["is_stale"],
            },
        }
    )


@system_bp.route("/system/processes", methods=["GET"])
def api_system_processes():
    limit = request.args.get("limit", default=100, type=int)
    search = request.args.get("search", default=None, type=str)
    sort_by = request.args.get("sort_by", default="memory", type=str)

    proc_entry = monitoring_service.get_processes()
    res = filter_and_sort_processes(
        proc_entry["data"] or [],
        limit=limit,
        search=search,
        sort_by=sort_by,
    )
    res["cache_meta"] = {
        "collected_at_iso": proc_entry["collected_at_iso"],
        "age_seconds": proc_entry["age_seconds"],
        "is_stale": proc_entry["is_stale"],
    }
    return jsonify(res)


@system_bp.route("/system/processes/<int:pid>", methods=["GET"])
def api_process_details(pid: int):
    data = get_process_details(pid)
    status_code = 404 if "error" in data else 200
    return jsonify(data), status_code


@system_bp.route("/system/startup", methods=["GET"])
def api_system_startup():
    entry = monitoring_service.get_startup_apps()
    data = dict(entry["data"] or {})
    data["cache_meta"] = {
        "collected_at_iso": entry["collected_at_iso"],
        "age_seconds": entry["age_seconds"],
        "is_stale": entry["is_stale"],
    }
    return jsonify(data)


@system_bp.route("/system/network", methods=["GET"])
def api_system_network():
    stats_entry = monitoring_service.get_network_stats()
    ifaces_entry = monitoring_service.get_network_interfaces()
    return jsonify(
        {
            "stats": stats_entry["data"],
            "interfaces": (ifaces_entry["data"] or {}).get("interfaces", []),
            "cache_meta": {
                "collected_at_iso": stats_entry["collected_at_iso"],
                "age_seconds": stats_entry["age_seconds"],
                "is_stale": stats_entry["is_stale"],
            },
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


# --- Storage endpoints backed by single-pass ScanService ---

@system_bp.route("/storage/scan", methods=["POST"])
def api_storage_start_scan():
    payload = request.get_json(silent=True) or {}
    path = payload.get("path")
    limit = payload.get("limit", 10)
    force_refresh = bool(payload.get("refresh", False))
    job = scan_service.start_scan_job(path=path, limit=limit, force_refresh=force_refresh)
    if "error" in job:
        return jsonify(job), 400
    return jsonify(job), 202 if job["status"] == "running" else 200


@system_bp.route("/storage/scan/<job_id>", methods=["GET"])
def api_storage_scan_status(job_id: str):
    job = scan_service.get_job_status(job_id)
    if job is None:
        return jsonify({"error": "Scan job not found."}), 404
    return jsonify(job)


@system_bp.route("/storage/scan/<job_id>/cancel", methods=["POST"])
def api_storage_scan_cancel(job_id: str):
    ok = scan_service.cancel_job(job_id)
    if not ok:
        return jsonify({"error": "Scan job not found."}), 404
    return jsonify({"status": "cancelling", "job_id": job_id})


@system_bp.route("/storage/largest-folders", methods=["GET"])
def api_storage_largest_folders():
    path = request.args.get("path")
    limit = request.args.get("limit", default=10, type=int)
    force = request.args.get("refresh", default=0, type=int) == 1
    data = scan_service.get_or_scan(path=path, limit=limit, force_refresh=force)
    if "error" in data:
        return jsonify({"error": data["error"], "folders": []}), 400
    return jsonify(
        {
            "folders": data.get("folders", []),
            "direct_files_size_bytes": data.get("direct_files_size_bytes", 0),
            "direct_files_size_formatted": data.get("direct_files_size_formatted", "0 B"),
            "direct_files_count": data.get("direct_files_count", 0),
            "scan_meta": data.get("scan_meta", {}),
            "cache_meta": data.get("cache_meta", {}),
        }
    )


@system_bp.route("/storage/largest-files", methods=["GET"])
def api_storage_largest_files():
    path = request.args.get("path")
    limit = request.args.get("limit", default=10, type=int)
    force = request.args.get("refresh", default=0, type=int) == 1
    data = scan_service.get_or_scan(path=path, limit=limit, force_refresh=force)
    if "error" in data:
        return jsonify({"error": data["error"], "files": []}), 400
    return jsonify(
        {
            "files": data.get("files", []),
            "total_files_found": data.get("total_files_found", 0),
            "scan_meta": data.get("scan_meta", {}),
            "cache_meta": data.get("cache_meta", {}),
        }
    )


@system_bp.route("/storage/file-types", methods=["GET"])
def api_storage_file_types():
    path = request.args.get("path")
    force = request.args.get("refresh", default=0, type=int) == 1
    data = scan_service.get_or_scan(path=path, force_refresh=force)
    if "error" in data:
        return jsonify({"error": data["error"], "categories": []}), 400
    return jsonify(
        {
            "categories": data.get("categories", []),
            "total_files": data.get("total_files", 0),
            "total_size_bytes": data.get("total_size_bytes", 0),
            "total_size_formatted": data.get("total_size_formatted", "0 B"),
            "scan_meta": data.get("scan_meta", {}),
            "cache_meta": data.get("cache_meta", {}),
        }
    )


@system_bp.route("/storage/duplicates", methods=["GET"])
def api_storage_duplicates():
    path = request.args.get("path")
    limit = request.args.get("limit", default=20, type=int)
    force = request.args.get("refresh", default=0, type=int) == 1
    data = scan_service.get_or_duplicates(path=path, limit=limit, force_refresh=force)
    status = 400 if "error" in data else 200
    return jsonify(data), status
