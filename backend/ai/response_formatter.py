"""Structured evidence-based investigation report formatter."""

import json
import re


def _infer_investigation_type(query: str, tools_used: list[str]) -> str:
    q = query.lower()
    joined_tools = " ".join(tools_used)
    if any(k in joined_tools for k in ("disk", "largest", "file_type", "duplicate", "drives")) or "drive" in q or "storage" in q or "full" in q:
        return "storage"
    if "memory" in joined_tools or "ram" in q or "memory" in q:
        return "memory"
    if "cpu" in joined_tools or "cpu" in q or "slow" in q:
        return "performance"
    if "startup" in joined_tools or "startup" in q or "boot" in q:
        return "startup"
    if "network" in joined_tools or "network" in q or "wifi" in q:
        return "network"
    if "process" in joined_tools or "process" in q:
        return "processes"
    return "general"


def format_investigation_report(
    user_query: str,
    raw_ai_text: str,
    evidence_records: list[dict],
    tools_used: list[str],
    limitations: list[str] | None = None,
) -> dict:
    """Parse AI output into a structured evidence-based report dictionary."""
    limitations = list(limitations or [])
    parsed_json = None

    # Try extracting a JSON block if the model returned structured JSON
    json_match = re.search(r"```json\s*(\{.*?\})\s*```", raw_ai_text, re.DOTALL)
    if json_match:
        try:
            parsed_json = json.loads(json_match.group(1))
        except json.JSONDecodeError:
            parsed_json = None
    elif raw_ai_text.strip().startswith("{"):
        try:
            parsed_json = json.loads(raw_ai_text.strip())
        except json.JSONDecodeError:
            parsed_json = None

    inv_type = _infer_investigation_type(user_query, tools_used)

    if isinstance(parsed_json, dict):
        title = parsed_json.get("title") or f"{inv_type.title()} Investigation"
        summary = parsed_json.get("summary") or raw_ai_text
        findings = parsed_json.get("findings") or []
        recommendations = parsed_json.get("recommendations") or []
        model_limits = parsed_json.get("limitations") or []
        limitations.extend([str(x) for x in model_limits if x])
    else:
        title = f"{inv_type.title()} Investigation"
        summary = raw_ai_text.strip() or "Investigation completed."
        findings = []
        recommendations = []

    return {
        "title": title,
        "investigation_type": inv_type,
        "status": "completed",
        "summary": summary,
        "findings": findings,
        "evidence": evidence_records,
        "recommendations": recommendations,
        "tools_used": list(dict.fromkeys(tools_used)),
        "limitations": list(dict.fromkeys(limitations)),
    }
