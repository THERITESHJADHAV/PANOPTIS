"""AI Assistant chat and investigation API routes."""

from flask import Blueprint, current_app, jsonify, request
from backend.ai.agent import PanoptisAgent
from backend.ai.gemini_client import GeminiClientError

assistant_bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")


@assistant_bp.route("/chat", methods=["POST"])
def assistant_chat():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    conversation_id = payload.get("conversation_id")

    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400
    if len(message) > 2000:
        return jsonify({"error": "Message is too long (max 2000 characters)."}), 400

    api_key = current_app.config.get("GEMINI_API_KEY", "")
    model = current_app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

    try:
        agent = PanoptisAgent(
            api_key=api_key,
            model=model,
            max_tool_calls=current_app.config.get("AI_MAX_TOOL_CALLS", 6),
            timeout_seconds=current_app.config.get("AI_REQUEST_TIMEOUT", 45),
        )
        report = agent.investigate(user_query=message, conversation_id=conversation_id)
        return jsonify(report), 200
    except GeminiClientError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        return jsonify({"error": f"Investigation failed: {exc}"}), 500
