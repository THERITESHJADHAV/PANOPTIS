"""Flask API routes for AI Root Cause Analysis (RCA)."""

from flask import Blueprint, current_app, jsonify, request
from backend.services.rca_service import rca_service

rca_bp = Blueprint("rca", __name__, url_prefix="/api/rca")


@rca_bp.route("/analyze", methods=["POST"])
def start_rca_analysis():
    """Start or join a non-blocking Root Cause Analysis background job."""
    payload = request.get_json(silent=True) or {}
    force_refresh = bool(payload.get("refresh", False))
    app = current_app._get_current_object()
    job = rca_service.start_analysis(app, force_refresh=force_refresh)
    status_code = 202 if job["status"] == "running" else 200
    return jsonify(job), status_code


@rca_bp.route("/status/<job_id>", methods=["GET"])
def get_rca_status(job_id: str):
    """Return current stage progress and final RCA report when completed."""
    job = rca_service.get_job_status(job_id)
    if job is None:
        return jsonify({"error": "RCA job not found."}), 404
    return jsonify(job)


@rca_bp.route("/latest", methods=["GET"])
def get_latest_rca():
    """Return the latest cached RCA result if fresh."""
    cached = rca_service.get_latest_cached()
    if cached is None:
        return jsonify({"cached": False, "result": None}), 200
    return jsonify({"cached": True, "result": cached}), 200
