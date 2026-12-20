"""Application settings and read-only policy routes."""

import os
from flask import Blueprint, current_app, jsonify, request
from backend.database.db import db
from backend.database.models import (
    ApplicationSetting,
    ChatMessage,
    Investigation,
    InvestigationEvidence,
    SystemSnapshot,
)
from backend.ai.gemini_client import GeminiClient, GeminiClientError

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")


def _mask_key(api_key: str) -> str:
    """Return a masked representation of an API key, never plaintext."""
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:4]}{'*' * (len(api_key) - 8)}{api_key[-4:]}"


@settings_bp.route("", methods=["GET"])
def get_settings():
    api_key = current_app.config.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")
    model = current_app.config.get("GEMINI_MODEL") or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    return jsonify(
        {
            "gemini_configured": bool(api_key),
            "gemini_key_masked": _mask_key(api_key),
            "gemini_model": model,
            "mode": "strictly_read_only",
            "database_counts": {
                "investigations": Investigation.query.count(),
                "evidence_records": InvestigationEvidence.query.count(),
                "chat_messages": ChatMessage.query.count(),
                "system_snapshots": SystemSnapshot.query.count(),
            },
            "custom_settings": [s.to_dict() for s in ApplicationSetting.query.all()],
        }
    )


@settings_bp.route("", methods=["POST"])
def update_settings():
    payload = request.get_json(silent=True) or {}

    if "gemini_model" in payload and isinstance(payload["gemini_model"], str):
        model = payload["gemini_model"].strip()
        if model:
            current_app.config["GEMINI_MODEL"] = model
            os.environ["GEMINI_MODEL"] = model

    # Accept runtime API key update in memory/env without storing plaintext in SQLite
    if "gemini_api_key" in payload and isinstance(payload["gemini_api_key"], str):
        new_key = payload["gemini_api_key"].strip()
        if new_key:
            current_app.config["GEMINI_API_KEY"] = new_key
            os.environ["GEMINI_API_KEY"] = new_key

    return jsonify({"status": "updated", "gemini_configured": bool(current_app.config.get("GEMINI_API_KEY"))})


@settings_bp.route("/clear-history", methods=["POST"])
def clear_history():
    """Explicitly clear locally stored investigation history, chat logs, and snapshots."""
    InvestigationEvidence.query.delete()
    Investigation.query.delete()
    ChatMessage.query.delete()
    SystemSnapshot.query.delete()
    db.session.commit()
    return jsonify({"status": "cleared", "message": "Local investigation history has been cleared."})


@settings_bp.route("/test-ai", methods=["POST"])
def test_ai():
    """Verify Gemini API key and model connectivity."""
    api_key = current_app.config.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY", "")
    model = current_app.config.get("GEMINI_MODEL") or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    try:
        client = GeminiClient(api_key=api_key, model=model)
        result = client.test_connection()
        return jsonify(result), (200 if result["ok"] else 502)
    except GeminiClientError as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400
