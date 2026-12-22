"""Global Explanation Mode preference, Glossary, and Dual-Mode Explanation API routes."""

import json
from flask import Blueprint, jsonify, request

from backend.ai.explanation_service import (
    FEATURE_HELP,
    GLOSSARY,
    VALID_MODES,
    build_feature_explanation,
    derive_dual_rca_views,
    normalize_mode,
)
from backend.database.db import db
from backend.database.models import ApplicationSetting, Investigation
from backend.services.monitoring_service import monitoring_service

explanation_bp = Blueprint("explanation", __name__, url_prefix="/api")

EXPLANATION_MODE_SETTING = "explanation_mode"


def get_saved_explanation_mode() -> str:
    """Return persisted explanation mode ('beginner' by default)."""
    row = ApplicationSetting.query.filter_by(setting_name=EXPLANATION_MODE_SETTING).first()
    if row and row.setting_value in VALID_MODES:
        return row.setting_value
    return "beginner"


@explanation_bp.route("/preferences/explanation-mode", methods=["GET"])
def api_get_explanation_mode():
    return jsonify({"mode": get_saved_explanation_mode(), "supported_modes": list(VALID_MODES)})


@explanation_bp.route("/preferences/explanation-mode", methods=["POST"])
def api_set_explanation_mode():
    payload = request.get_json(silent=True) or {}
    raw_mode = payload.get("mode")
    if not isinstance(raw_mode, str) or raw_mode.strip().lower() not in VALID_MODES:
        return jsonify({"error": f"Invalid mode. Supported modes: {list(VALID_MODES)}"}), 400

    mode = normalize_mode(raw_mode)
    row = ApplicationSetting.query.filter_by(setting_name=EXPLANATION_MODE_SETTING).first()
    if row is None:
        row = ApplicationSetting(setting_name=EXPLANATION_MODE_SETTING, setting_value=mode)
        db.session.add(row)
    else:
        row.setting_value = mode
    db.session.commit()
    return jsonify({"status": "updated", "mode": mode})


@explanation_bp.route("/glossary", methods=["GET"])
def api_get_glossary():
    """Return static Beginner/Technical glossary and contextual feature help."""
    return jsonify({"terms": GLOSSARY, "feature_help": FEATURE_HELP})


@explanation_bp.route("/explanations/<feature>", methods=["GET"])
def api_get_feature_explanation(feature: str):
    """Return dual-mode explanation using cached monitoring telemetry (no new scan)."""
    metrics = {
        "cpu": (monitoring_service.get_cpu() or {}).get("data") or {},
        "cpu_info": (monitoring_service.get_cpu_info() or {}).get("data") or {},
        "memory": (monitoring_service.get_memory() or {}).get("data") or {},
        "disks": ((monitoring_service.get_disks() or {}).get("data") or {}).get("usage") or {},
    }
    return jsonify(build_feature_explanation(feature, metrics))


@explanation_bp.route("/investigations/<int:inv_id>/explanation", methods=["GET"])
def api_get_investigation_explanation(inv_id: int):
    """Derive Beginner & Technical views for a saved investigation without altering facts."""
    inv = db.session.get(Investigation, inv_id)
    if inv is None:
        return jsonify({"error": "Investigation not found."}), 404

    try:
        report = json.loads(inv.report_json) if inv.report_json else {}
    except json.JSONDecodeError:
        report = {}

    if isinstance(report, dict) and report.get("views"):
        views = report["views"]
    elif inv.investigation_type == "root_cause" and isinstance(report, dict):
        views = derive_dual_rca_views(report)
    else:
        views = {
            "beginner": {
                "title": inv.title,
                "summary": inv.summary or "Saved investigation summary.",
                "why_it_matters": "Based on the system measurements recorded at the time of this check.",
            },
            "technical": {
                "title": inv.title,
                "summary": inv.summary or "Saved investigation summary.",
                "why_it_matters": f"Type: {inv.investigation_type} | Recorded: {inv.created_at.isoformat() if inv.created_at else 'N/A'}",
            },
        }

    return jsonify({"investigation_id": inv.id, "views": views})
