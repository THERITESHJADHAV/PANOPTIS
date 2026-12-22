"""AI Assistant chat and streaming investigation API routes."""

import json
import queue
import threading
from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context
from backend.ai.agent import PanoptisAgent
from backend.ai.gemini_client import GeminiClientError
from backend.routes.explanation_routes import get_saved_explanation_mode

assistant_bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")


@assistant_bp.route("/chat", methods=["POST"])
def assistant_chat():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    conversation_id = payload.get("conversation_id")
    mode = payload.get("explanation_mode") or get_saved_explanation_mode()
    mode = payload.get("explanation_mode") or get_saved_explanation_mode()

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
        report = agent.investigate(user_query=message, conversation_id=conversation_id, explanation_mode=mode)
        return jsonify(report), 200
    except GeminiClientError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        return jsonify({"error": f"Investigation failed: {exc}"}), 500


@assistant_bp.route("/chat/stream", methods=["POST"])
def assistant_chat_stream():
    """Stream real-time investigation stages, immediate evidence, and final report as NDJSON."""
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    conversation_id = payload.get("conversation_id")
    mode = payload.get("explanation_mode") or get_saved_explanation_mode()
    mode = payload.get("explanation_mode") or get_saved_explanation_mode()

    if not message:
        return jsonify({"error": "Message cannot be empty."}), 400
    if len(message) > 2000:
        return jsonify({"error": "Message is too long (max 2000 characters)."}), 400

    app = current_app._get_current_object()
    api_key = app.config.get("GEMINI_API_KEY", "")
    model = app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    max_calls = app.config.get("AI_MAX_TOOL_CALLS", 6)
    timeout_s = app.config.get("AI_REQUEST_TIMEOUT", 45)

    ev_queue: queue.Queue = queue.Queue()

    def _run_agent():
        with app.app_context():
            try:
                agent = PanoptisAgent(
                    api_key=api_key,
                    model=model,
                    max_tool_calls=max_calls,
                    timeout_seconds=timeout_s,
                )
                report = agent.investigate(
                    user_query=message,
                    conversation_id=conversation_id,
                    on_event=lambda ev: ev_queue.put(ev),
                    explanation_mode=mode,
                )
                ev_queue.put({"type": "report", "report": report})
            except GeminiClientError as exc:
                ev_queue.put({"type": "error", "error": str(exc)})
            except Exception as exc:
                ev_queue.put({"type": "error", "error": f"Investigation failed: {exc}"})
            finally:
                ev_queue.put(None)

    threading.Thread(target=_run_agent, daemon=True).start()

    def _generate():
        while True:
            item = ev_queue.get()
            if item is None:
                break
            yield json.dumps(item) + "\n"

    return Response(stream_with_context(_generate()), mimetype="application/x-ndjson")
