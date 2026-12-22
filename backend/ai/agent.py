"""Main PANOPTIS AI agent orchestrator using Gemini Function Calling and shared cache."""

import json
import re
import time
import uuid

from config import Config
from backend.ai.explanation_service import normalize_mode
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
Avoid calling the same tool repeatedly with identical arguments.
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


def _try_local_fast_path(user_query: str) -> dict | None:
    """Answer simple factual queries immediately from cached measurements without calling Gemini."""
    q = re.sub(r"[^\w\s]", "", user_query.lower()).strip()

    # Only match direct factual queries (never 'why', 'slow', 'report', 'explain', 'compare')
    if any(w in q for w in ("why", "slow", "report", "explain", "compare", "recommend", "full", "consuming")):
        return None

    if q in ("how much ram is available", "available ram", "free ram", "how much memory is available"):
        mem = execute_approved_tool("get_memory_usage", {})["result"]
        return {
            "title": "Available RAM Check",
            "summary": f"You currently have {mem['available_formatted']} of RAM available out of {mem['total_formatted']} total ({mem['percent']}% used).",
            "findings": [
                f"Total RAM: {mem['total_formatted']}",
                f"Used RAM: {mem['used_formatted']} ({mem['percent']}%)",
                f"Available RAM: {mem['available_formatted']}",
            ],
            "tools_used": ["get_memory_usage"],
            "evidence": [{"tool_name": "get_memory_usage", "arguments": {}, "data": mem}],
            "fast_path": True,
        }

    if q in ("what is my cpu usage", "current cpu usage", "cpu usage"):
        cpu = execute_approved_tool("get_cpu_usage", {})["result"]
        return {
            "title": "Current CPU Usage",
            "summary": f"Your overall CPU utilization is currently {cpu['overall_percent']}% across {cpu['core_count_logical']} logical cores.",
            "findings": [
                f"Overall CPU utilization: {cpu['overall_percent']}%",
                f"Logical cores: {cpu['core_count_logical']}",
            ],
            "tools_used": ["get_cpu_usage"],
            "evidence": [{"tool_name": "get_cpu_usage", "arguments": {}, "data": cpu}],
            "fast_path": True,
        }

    if q in ("what is my uptime", "system uptime", "how long has my pc been on"):
        sys_info = execute_approved_tool("get_system_info", {})["result"]
        return {
            "title": "System Uptime Check",
            "summary": f"Your PC ({sys_info['computer_name']}) has been running for {sys_info['uptime_formatted']}.",
            "findings": [f"System uptime: {sys_info['uptime_formatted']}"],
            "tools_used": ["get_system_info"],
            "evidence": [{"tool_name": "get_system_info", "arguments": {}, "data": sys_info}],
            "fast_path": True,
        }

    return None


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

    def _persist_investigation(
        self,
        user_query: str,
        conv_id: str,
        report: dict,
        evidence_records: list[dict],
    ) -> dict:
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

    def investigate(
        self,
        user_query: str,
        conversation_id: str | None = None,
        on_event=None,
        explanation_mode: str = "beginner",
    ) -> dict:
        """Run a full read-only AI investigation and persist the report to SQLite."""
        from google.genai import types

        mode = normalize_mode(explanation_mode)
        conv_id = conversation_id or str(uuid.uuid4())
        start_time = time.monotonic()

        db.session.add(ChatMessage(conversation_id=conv_id, role="user", message=user_query))
        db.session.commit()

        # Check fast-path for simple factual queries
        fast = _try_local_fast_path(user_query)
        if fast is not None:
            report = format_investigation_report(
                user_query=user_query,
                raw_ai_text=json.dumps(
                    {
                        "title": fast["title"],
                        "summary": fast["summary"],
                        "findings": fast["findings"],
                        "recommendations": [],
                        "limitations": [],
                    }
                ),
                evidence_records=fast["evidence"],
                tools_used=fast["tools_used"],
                limitations=[],
            )
            report["fast_path"] = True
            report["explanation_mode"] = mode
            report["views"] = {
                "beginner": {
                    "title": fast["title"],
                    "summary": fast["summary"] + " (Measured directly from your live system.)",
                },
                "technical": {
                    "title": fast["title"],
                    "summary": f"{fast['summary']} [Source: MonitoringService cache; fast-path template]",
                },
            }
            return self._persist_investigation(user_query, conv_id, report, fast["evidence"])

        if on_event:
            on_event({"type": "stage", "stage": "Selecting diagnostic tools with Gemini..."})

        mode_instruction = (
            "\n\nEXPLANATION MODE: BEGINNER. Use simple, everyday English, short sentences, "
            "avoid unexplained jargon, explain what technical terms mean, and give safe manual suggestions."
            if mode == "beginner"
            else "\n\nEXPLANATION MODE: TECHNICAL. Use accurate OS/hardware terminology, exact measurements "
            "and units, supporting/contradictory evidence, and measurement limitations."
        )
        system_prompt = PANOPTIS_SYSTEM_INSTRUCTION + mode_instruction

        contents: list = [
            types.Content(role="user", parts=[types.Part.from_text(text=user_query)])
        ]
        tools_used: list[str] = []
        evidence_records: list[dict] = []
        seen_calls: dict[str, dict] = {}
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
                system_instruction=system_prompt,
            )

            function_calls = getattr(response, "function_calls", None) or []
            if not function_calls:
                final_text = getattr(response, "text", "") or ""
                break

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
                dedup_key = f"{fc.name}:{json.dumps(args, sort_keys=True)}"

                if on_event:
                    on_event({"type": "stage", "stage": f"Collecting evidence: {fc.name}..."})

                if dedup_key in seen_calls:
                    outcome = seen_calls[dedup_key]
                else:
                    outcome = execute_approved_tool(fc.name, args)
                    seen_calls[dedup_key] = outcome

                tools_used.append(fc.name)
                if outcome["ok"]:
                    ev_item = {"tool_name": fc.name, "arguments": args, "data": outcome["result"]}
                    if dedup_key not in [f"{e['tool_name']}:{json.dumps(e['arguments'], sort_keys=True)}" for e in evidence_records]:
                        evidence_records.append(ev_item)
                        if on_event:
                            on_event({"type": "evidence", "evidence": ev_item})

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

            if on_event:
                on_event({"type": "stage", "stage": "Generating AI explanation from collected evidence..."})

            if tool_call_count >= self.max_tool_calls:
                final_resp = self.client.generate(
                    contents=contents,
                    tools=None,
                    system_instruction=system_prompt,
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
        report["explanation_mode"] = mode
        return self._persist_investigation(user_query, conv_id, report, evidence_records)
