"""Investigation history retrieval and deletion API routes."""

from flask import Blueprint, jsonify, request
from backend.database.db import db
from backend.database.models import Investigation

history_bp = Blueprint("history", __name__, url_prefix="/api/history")


@history_bp.route("", methods=["GET"])
def list_history():
    """Return saved investigations, optionally filtered by search query."""
    query_text = (request.args.get("q") or "").strip()
    limit = request.args.get("limit", default=50, type=int)
    limit = max(1, min(limit, 200))

    stmt = Investigation.query
    if query_text:
        like_pattern = f"%{query_text}%"
        stmt = stmt.filter(
            db.or_(
                Investigation.user_query.ilike(like_pattern),
                Investigation.title.ilike(like_pattern),
                Investigation.summary.ilike(like_pattern),
                Investigation.investigation_type.ilike(like_pattern),
            )
        )

    rows = stmt.order_by(Investigation.created_at.desc()).limit(limit).all()
    return jsonify(
        {
            "count": len(rows),
            "investigations": [r.to_dict(include_details=False) for r in rows],
        }
    )


@history_bp.route("/<int:investigation_id>", methods=["GET"])
def get_history_detail(investigation_id: int):
    """Retrieve a single investigation with full report and evidence."""
    inv = db.session.get(Investigation, investigation_id)
    if inv is None:
        return jsonify({"error": "Investigation not found."}), 404
    return jsonify(inv.to_dict(include_details=True))


@history_bp.route("/<int:investigation_id>", methods=["DELETE"])
def delete_history_item(investigation_id: int):
    """Delete a single investigation record from the local SQLite database."""
    inv = db.session.get(Investigation, investigation_id)
    if inv is None:
        return jsonify({"error": "Investigation not found."}), 404
    db.session.delete(inv)
    db.session.commit()
    return jsonify({"status": "deleted", "id": investigation_id})
