"""Background Root Cause Analysis (RCA) orchestrator combining rules and Gemini AI."""

import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from config import Config
from backend.ai.explanation_service import derive_dual_rca_views
from backend.ai.gemini_client import GeminiClient, GeminiClientError
from backend.ai.rca_engine import analyze_root_causes
from backend.database.db import db
from backend.database.models import Investigation, InvestigationEvidence, SystemSnapshot
from backend.services.monitoring_service import monitoring_service

RCA_STAGES = [
    "Collecting system metrics",
    "Analyzing resource utilization",
    "Correlating performance indicators",
    "Identifying root causes",
    "Generating AI explanation",
    "Investigation completed",
]

RCA_SYSTEM_PROMPT = """You are PANOPTIS Root Cause Analysis (RCA) Assistant.
You receive compact, rule-scored system evidence collected from a Windows PC.
Your job is to explain the most likely root cause in clear, non-technical language.

Strict rules:
- Rely ONLY on the provided measurements. Never invent numbers, percentages, or process names.
- Distinguish confirmed observations from possible causes (do not claim paging or causation without proof).
- If no clear bottleneck was found, clearly state that no clear bottleneck was identified.
- Provide safe, manual recommendations only (never suggest destructive commands).

Return ONLY a ```json block with this exact schema:
```json
{
  "summary": "1-2 sentence plain-English summary of the primary finding.",
  "primary_explanation": "Clear explanation of why this is the most likely root cause.",
  "contributing_factors": ["Factor 1", "Factor 2"],
  "recommendations": ["Safe manual action 1", "Safe manual action 2"],
  "limitations": ["Any uncertainty or missing data note"]
}
```"""


def _parse_ai_rca_json(raw_text: str) -> dict | None:
    if not raw_text:
        return None
    match = re.search(r"```json\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    candidate = match.group(1) if match else raw_text.strip()
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and isinstance(parsed.get("summary"), str):
            return parsed
    except json.JSONDecodeError:
        return None
    return None


class RCAService:
    """Manages non-blocking RCA jobs, single-flight concurrency, caching, and persistence."""

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="panoptis-rca")
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._active_job_id: str | None = None
        self._latest_result: dict | None = None
        self._latest_ts: float = 0.0

    def get_latest_cached(self) -> dict | None:
        with self._lock:
            if self._latest_result is not None and (time.time() - self._latest_ts) <= Config.RCA_CACHE_TTL_SECONDS:
                return self._latest_result
            return None

    def start_analysis(self, app, force_refresh: bool = False) -> dict:
        """Start an RCA background job or join an already-running job."""
        with self._lock:
            if self._active_job_id and self._active_job_id in self._jobs:
                active = self._jobs[self._active_job_id]
                if active["status"] == "running":
                    return {"job_id": active["job_id"], "status": "running", "deduplicated": True}

            if not force_refresh and self._latest_result is not None:
                age = time.time() - self._latest_ts
                if age <= Config.RCA_CACHE_TTL_SECONDS:
                    job_id = str(uuid.uuid4())
                    self._jobs[job_id] = {
                        "job_id": job_id,
                        "status": "completed",
                        "stage_index": 6,
                        "stage": RCA_STAGES[-1],
                        "cached": True,
                        "result": self._latest_result,
                        "error": None,
                    }
                    return {"job_id": job_id, "status": "completed", "cached": True}

            job_id = str(uuid.uuid4())
            self._active_job_id = job_id
            self._jobs[job_id] = {
                "job_id": job_id,
                "status": "running",
                "stage_index": 1,
                "stage": RCA_STAGES[0],
                "cached": False,
                "result": None,
                "error": None,
            }

        self._executor.submit(self._run_pipeline, app, job_id)
        return {"job_id": job_id, "status": "running", "cached": False}

    def get_job_status(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def _set_stage(self, job_id: str, idx: int) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job["stage_index"] = idx
                job["stage"] = RCA_STAGES[min(idx - 1, len(RCA_STAGES) - 1)]

    def _run_pipeline(self, app, job_id: str) -> None:
        start_perf = time.perf_counter()
        with app.app_context():
            try:
                # Stage 1: Collect system metrics from shared monitoring cache
                self._set_stage(job_id, 1)
                cpu = (monitoring_service.get_cpu() or {}).get("data") or {}
                memory = (monitoring_service.get_memory() or {}).get("data") or {}
                disks = ((monitoring_service.get_disks() or {}).get("data") or {}).get("usage") or {}
                disk_io = (monitoring_service.get_disk_io() or {}).get("data")
                net_stats = (monitoring_service.get_network_stats() or {}).get("data") or {}
                net_ifaces = ((monitoring_service.get_network_interfaces() or {}).get("data") or {}).get("interfaces") or []
                processes = (monitoring_service.get_processes() or {}).get("data") or []
                startup_apps = (monitoring_service.get_startup_apps() or {}).get("data") or {}
                history = monitoring_service.get_recent_history(window_seconds=60)

                try:
                    db_snaps = [
                        s.to_dict()
                        for s in SystemSnapshot.query.order_by(SystemSnapshot.created_at.desc()).limit(10).all()
                    ]
                except Exception:
                    db_snaps = []

                # Stage 2 & 3 & 4: Analyze, correlate, and score root causes
                self._set_stage(job_id, 2)
                metrics_bundle = {
                    "cpu": cpu,
                    "memory": memory,
                    "disks": disks,
                    "disk_io": disk_io,
                    "network_stats": net_stats,
                    "network_interfaces": net_ifaces,
                    "processes": processes,
                    "startup_apps": startup_apps,
                    "history": history,
                    "db_snapshots": db_snaps,
                }
                self._set_stage(job_id, 3)
                rca_result = analyze_root_causes(metrics_bundle)
                self._set_stage(job_id, 4)

                # Stage 5: Generate AI explanation using compact summarized evidence
                self._set_stage(job_id, 5)
                ai_used = False
                explanation_source = "rule_based_fallback"
                ai_error = None

                compact_payload = {
                    "primary_root_cause": rca_result["primary_root_cause"],
                    "candidates": [
                        {
                            "category": c["category"],
                            "title": c["title"],
                            "severity": c["severity"],
                            "evidence_score": c["evidence_score"],
                            "supporting_metrics": c["supporting_metrics"],
                        }
                        for c in rca_result["candidates"][:4]
                    ],
                    "evidence": rca_result["evidence"][:8],
                    "top_processes": rca_result["top_processes"][:5],
                    "limitations": rca_result["limitations"],
                }

                api_key = app.config.get("GEMINI_API_KEY", "")
                model = app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

                if api_key:
                    try:
                        client = GeminiClient(api_key=api_key, model=model)
                        resp = client.generate(
                            contents=f"Analyze this compact PC diagnostic evidence:\n{json.dumps(compact_payload)}",
                            tools=None,
                            system_instruction=RCA_SYSTEM_PROMPT,
                        )
                        parsed_ai = _parse_ai_rca_json(getattr(resp, "text", "") or "")
                        if parsed_ai:
                            ai_used = True
                            explanation_source = "gemini_ai"
                            rca_result["summary"] = parsed_ai["summary"]
                            if parsed_ai.get("primary_explanation"):
                                rca_result["primary_root_cause"]["explanation"] = parsed_ai["primary_explanation"]
                            if isinstance(parsed_ai.get("contributing_factors"), list) and parsed_ai["contributing_factors"]:
                                rca_result["contributing_factors"] = parsed_ai["contributing_factors"]
                            if isinstance(parsed_ai.get("recommendations"), list) and parsed_ai["recommendations"]:
                                rca_result["recommendations"] = parsed_ai["recommendations"]
                            if isinstance(parsed_ai.get("limitations"), list):
                                rca_result["limitations"] = list(
                                    dict.fromkeys(rca_result["limitations"] + parsed_ai["limitations"])
                                )
                        else:
                            ai_error = "Gemini returned an invalid structured response; using rule-based analysis."
                            rca_result["limitations"].append(ai_error)
                    except GeminiClientError as exc:
                        ai_error = f"Gemini unavailable ({exc}); explanation generated using rule-based analysis."
                        rca_result["limitations"].append(ai_error)
                else:
                    ai_error = "Gemini API key not configured; explanation generated using rule-based analysis."
                    rca_result["limitations"].append(ai_error)

                duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
                timestamp_iso = datetime.now(timezone.utc).isoformat()

                final_report = {
                    "status": "completed",
                    "summary": rca_result["summary"],
                    "primary_root_cause": rca_result["primary_root_cause"],
                    "candidates": rca_result["candidates"],
                    "category_scores": rca_result.get("category_scores", []),
                    "contributing_factors": rca_result["contributing_factors"],
                    "evidence": rca_result["evidence"],
                    "top_processes": rca_result["top_processes"],
                    "recommendations": rca_result["recommendations"],
                    "limitations": list(dict.fromkeys(rca_result["limitations"])),
                    "ai_used": ai_used,
                    "explanation_source": explanation_source,
                    "ai_notice": ai_error,
                    "duration_ms": duration_ms,
                    "investigation_timestamp": timestamp_iso,
                }
                final_report["views"] = derive_dual_rca_views(final_report)

                # Persist to Investigation history safely
                try:
                    primary = final_report["primary_root_cause"]
                    inv = Investigation(
                        user_query="Analyze System Performance (Root Cause Analysis)",
                        investigation_type="root_cause",
                        title=f"RCA: {primary['title']}",
                        status="completed",
                        summary=final_report["summary"],
                        report_json=json.dumps(final_report),
                        primary_root_cause=primary["title"],
                        severity=primary["severity"],
                        evidence_score=primary["evidence_score"],
                        duration_ms=duration_ms,
                    )
                    db.session.add(inv)
                    db.session.flush()
                    db.session.add(
                        InvestigationEvidence(
                            investigation_id=inv.id,
                            tool_name="rca_correlation_engine",
                            evidence_json=json.dumps(
                                {
                                    "evidence": final_report["evidence"],
                                    "candidates": final_report["candidates"],
                                    "top_processes": final_report["top_processes"],
                                }
                            ),
                        )
                    )
                    db.session.commit()
                    final_report["investigation_id"] = inv.id
                except Exception as db_exc:
                    db.session.rollback()
                    final_report["limitations"].append(f"Could not save to history: {db_exc}")

                self._set_stage(job_id, 6)
                with self._lock:
                    self._latest_result = final_report
                    self._latest_ts = time.time()
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "completed"
                        job["result"] = final_report
                    if self._active_job_id == job_id:
                        self._active_job_id = None

            except Exception as exc:
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "failed"
                        job["error"] = str(exc)
                    if self._active_job_id == job_id:
                        self._active_job_id = None


rca_service = RCAService()
