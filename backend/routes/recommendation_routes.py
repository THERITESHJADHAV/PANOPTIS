"""Flask API routes for the PANOPTIS AI Recommendation Engine."""

from datetime import datetime, timezone
from flask import Blueprint, current_app, jsonify, request

from backend.database.db import db
from backend.database.models import Recommendation
from backend.services.recommendation_service import recommendation_service

recommendations_bp = Blueprint("recommendations", __name__, url_prefix="/api/recommendations")


@recommendations_bp.route("/generate", methods=["POST"])
def generate_recommendations():
    """Start or join a non-blocking recommendation generation job."""
    payload = request.get_json(silent=True) or {}
    force_refresh = bool(payload.get("refresh", False))
    app = current_app._get_current_object()
    job = recommendation_service.start_generation(app, force_refresh=force_refresh)
    status_code = 202 if job["status"] == "running" else 200
    return jsonify(job), status_code


@recommendations_bp.route("/status/<job_id>", methods=["GET"])
def get_generation_status(job_id: str):
    """Poll recommendation generation job stage and result."""
    job = recommendation_service.get_job_status(job_id)
    if job is None:
        return jsonify({"error": "Recommendation job not found."}), 404
    return jsonify(job)


@recommendations_bp.route("", methods=["GET"])
def list_recommendations():
    """List recommendations with optional status, priority, and category filters."""
    status_filter = (request.args.get("status") or "").strip().lower()
    priority_filter = (request.args.get("priority") or "").strip().lower()
    category_filter = (request.args.get("category") or "").strip().lower()

    stmt = Recommendation.query
    if status_filter and status_filter != "all":
        stmt = stmt.filter(Recommendation.status == status_filter)
    if priority_filter and priority_filter != "all":
        stmt = stmt.filter(Recommendation.priority == priority_filter)
    if category_filter and category_filter != "all":
        stmt = stmt.filter(Recommendation.category == category_filter)

    rows = stmt.order_by(Recommendation.evidence_score.desc(), Recommendation.last_observed_at.desc()).all()
    return jsonify({"count": len(rows), "recommendations": [r.to_dict() for r in rows]})


@recommendations_bp.route("/summary", methods=["GET"])
def recommendations_summary():
    """Return counts by priority and lifecycle status."""
    all_rows = Recommendation.query.all()
    active_rows = [r for r in all_rows if r.status == "active"]
    return jsonify(
        {
            "total": len(all_rows),
            "active": len(active_rows),
            "critical": sum(1 for r in active_rows if r.priority == "critical"),
            "high": sum(1 for r in active_rows if r.priority == "high"),
            "medium": sum(1 for r in active_rows if r.priority == "medium"),
            "completed_or_resolved": sum(1 for r in all_rows if r.status in ("completed", "resolved")),
            "dismissed": sum(1 for r in all_rows if r.status == "dismissed"),
        }
    )


@recommendations_bp.route("/history", methods=["GET"])
def recommendations_history():
    """Return all historical recommendations ordered by most recently observed."""
    limit = request.args.get("limit", default=50, type=int)
    limit = max(1, min(limit, 200))
    rows = Recommendation.query.order_by(Recommendation.last_observed_at.desc()).limit(limit).all()
    return jsonify({"count": len(rows), "history": [r.to_dict() for r in rows]})


@recommendations_bp.route("/<int:rec_id>", methods=["GET"])
def get_recommendation(rec_id: int):
    rec = db.session.get(Recommendation, rec_id)
    if rec is None:
        return jsonify({"error": "Recommendation not found."}), 404
    return jsonify(rec.to_dict())


@recommendations_bp.route("/<int:rec_id>/complete", methods=["POST"])
def complete_recommendation(rec_id: int):
    """Mark a recommendation as user-completed (distinct from verified resolution)."""
    rec = db.session.get(Recommendation, rec_id)
    if rec is None:
        return jsonify({"error": "Recommendation not found."}), 404
    rec.status = "completed"
    rec.completed_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(rec.to_dict())


@recommendations_bp.route("/<int:rec_id>/dismiss", methods=["POST"])
def dismiss_recommendation(rec_id: int):
    rec = db.session.get(Recommendation, rec_id)
    if rec is None:
        return jsonify({"error": "Recommendation not found."}), 404
    rec.status = "dismissed"
    rec.dismissed_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify(rec.to_dict())


@recommendations_bp.route("/<int:rec_id>/restore", methods=["POST"])
def restore_recommendation(rec_id: int):
    rec = db.session.get(Recommendation, rec_id)
    if rec is None:
        return jsonify({"error": "Recommendation not found."}), 404
    rec.status = "active"
    rec.dismissed_at = None
    db.session.commit()
    return jsonify(rec.to_dict())


@recommendations_bp.route("/<int:rec_id>/recheck", methods=["POST"])
def recheck_recommendation(rec_id: int):
    """Recheck live system metrics to verify whether the original condition resolved."""
    updated = recommendation_service.recheck_recommendation(rec_id)
    if updated is None:
        return jsonify({"error": "Recommendation not found."}), 404
    return jsonify(updated)
