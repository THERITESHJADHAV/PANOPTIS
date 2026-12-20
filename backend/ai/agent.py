"""Main PANOPTIS AI agent orchestrator using Gemini Function Calling."""

import json
import time
import uuid
from google.genai import types

from config import Config
from backend.ai.gemini_client import GeminiClient, GeminiClientError
from backend.ai.tool_definitions import execute_approved_tool, get_gemini_tools
from backend.ai.response_formatter import format_investigation_report
from backend.database.db import db
from backend.database.models import ChatMessage, Investigation, InvestigationEvidence

PANOPTIS_SYSTEM_INSTRUCTION = """You are PANOPTIS, an AI-powered PC investigation assistant.
Your responsibility is to investigate the user's computer using approved diagnostic functions.
You must rely on actual system information returned by the diagnostic tools.
Never invent CPU usage, RAM consumption, disk usage, process information, or other system statistics.
When a user asks a question, identify which diagnostic functions are required and call them.
Use the returned evidence to generate clear explanations.
Clearly distinguish measured facts from possible explanations.
If information is unavailable, explain that it could not be collected.
You are strictly read-only. You must never delete, modify, move, rename, or create system files,
terminate processes, modify registry entries, change system settings, or execute arbitrary terminal commands.
Provide safe recommendations that users can review and perform manually if appropriate.
Use simple language and explain technical findings in an understandable way.

When you have finished collecting evidence, respond with a ```json block in this exact structure:
```json
{
  "title": "Short descriptive investigation title",
  "summary": "Clear, plain-English explanation grounded in the measured tool outputs.",
  "findings": ["Measured fact 1", "Measured fact 2"],
  "recommendations": ["Safe manual recommendation 1"],
  "limitations": ["Any unavailable metric or partial scan note, if applicable"]
}
```"""


class PanoptisAgent:
    """Single Python orchestrator managing Gemini tool calls and DB persistence."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tool_calls: int = Config.AI_MAX_TOOL_CALLS,
        timeout_seconds: int = Config.AI_REQUEST_TIMEOUT,
    ):
        self.client = GeminiClient(api_key=api_key, model=model)
        self.max_tool_calls = max_tool_calls
        self.timeout_seconds = timeout_seconds
        self.tools = get_gemini_tools()

    def investigate(self, user_query: str, conversation_id: str | None = None) -> dict:
        """Run a full read-only AI investigation and persist the report to SQLite."""
        conv_id = conversation_id or str(uuid.uuid4())
        start_time = time.monotonic()

        # Persist user chat message
        db.session.add(ChatMessage(conversation_id=conv_id, role="user", message=user_query))
        db.session.commit()

        contents: list = [
            types.Content(role="user", parts=[types.Part.from_text(text=user_query)])
        ]
        tools_used: list[str] = []
        evidence_records: list[dict] = []
        limitations: list[str] = []
        tool_call_count = 0
        final_text = ""

        while True:
            if time.monotonic() - start_time > self.timeout_seconds:
                limitations.append("Investigation reached request timeout before completion.")
                break

            response = self.client.generate(
                contents=contents,
                tools=self.tools,
                system_instruction=PANOPTIS_SYSTEM_INSTRUCTION,
            )

            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                final_text = getattr(response, "text", "") or ""
                break

            # Append model turn (with its function calls) to conversation history
            if response.candidates and response.candidates[0].content:
                contents.append(response.candidates[0].content)

            response_parts = []
            for fc in function_calls:
                if tool_call_count >= self.max_tool_calls:
                    limitations.append(
                        f"Reached maximum diagnostic tool-call limit ({self.max_tool_calls})."
                    )
                    response_parts.append(
                        types.Part.from_function_response(
                            name=fc.name,
                            response={"error": "Maximum tool call limit reached. Summarize with available evidence."},
                        )
                    )
                    continue

                tool_call_count += 1
                args = dict(fc.args) if fc.args else {}
                outcome = execute_approved_tool(fc.name, args)

                tools_used.append(fc.name)
                if outcome["ok"]:
                    evidence_records.append(
                        {"tool_name": fc.name, "arguments": args, "data": outcome["result"]}
                    )
                    # Note partial scans if reported by file_analyzer
                    res_data = outcome["result"]
                    if isinstance(res_data, dict):
                        scan_meta = res_data.get("scan_meta")
                        if isinstance(scan_meta, dict) and scan_meta.get("notes"):
                            limitations.extend(scan_meta["notes"])
                    tool_payload = {"result": outcome["result"]}
                else:
                    limitations.append(outcome["error"])
                    tool_payload = {"error": outcome["error"]}

                response_parts.append(
                    types.Part.from_function_response(name=fc.name, response=tool_payload)
                )

            contents.append(types.Content(role="user", parts=response_parts))

            if tool_call_count >= self.max_tool_calls:
                # One final generation without tools to force summary
                final_resp = self.client.generate(
                    contents=contents,
                    tools=None,
                    system_instruction=PANOPTIS_SYSTEM_INSTRUCTION,
                )
                final_text = getattr(final_resp, "text", "") or ""
                break

        report = format_investigation_report(
            user_query=user_query,
            raw_ai_text=final_text,
            evidence_records=evidence_records,
            tools_used=tools_used,
            limitations=limitations,
        )

        # Persist investigation & evidence
        inv = Investigation(
            user_query=user_query,
            investigation_type=report["investigation_type"],
            title=report["title"],
            status=report["status"],
            summary=report["summary"],
            report_json=json.dumps(report),
        )
        db.session.add(inv)
        db.session.flush()

        for ev in evidence_records:
            db.session.add(
                InvestigationEvidence(
                    investigation_id=inv.id,
                    tool_name=ev["tool_name"],
                    evidence_json=json.dumps(ev["data"]),
                )
            )

        db.session.add(
            ChatMessage(
                conversation_id=conv_id,
                role="assistant",
                message=report["summary"],
            )
        )
        db.session.commit()

        report["investigation_id"] = inv.id
        report["conversation_id"] = conv_id
        report["created_at"] = inv.created_at.isoformat() if inv.created_at else None
        return report
