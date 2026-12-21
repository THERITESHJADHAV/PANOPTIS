"""Background AI Recommendation Service with deduplication, Gemini validation, and lifecycle."""

import json
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from config import Config
from backend.ai.gemini_client import GeminiClient, GeminiClientError
from backend.ai.rca_engine import analyze_root_causes
from backend.ai.recommendation_engine import (
    evaluate_recommendation_resolution,
    generate_rule_recommendations,
)
from backend.database.db import db
from backend.database.models import Recommendation, SystemSnapshot
from backend.services.monitoring_service import monitoring_service
from backend.services.rca_service import rca_service
from backend.services.scan_service import scan_service

REC_STAGES = [
    "Collecting cached system metrics",
    "Checking root cause & history",
    "Generating rule-based candidates",
    "Refining with Gemini AI",
    "Saving deduplicated recommendations",
]

UNSAFE_ACTION_PATTERNS = (
    "taskkill",
    "kill -9",
    "rm -rf",
    "del /",
    "rmdir",
    "reg delete",
    "reg add",
    "disable defender",
    "disable antivirus",
    "sc stop",
    "net stop",
    "format ",
)

REC_SYSTEM_PROMPT = """You are PANOPTIS AI Recommendation Engine.
You receive compact, evidence-backed PC recommendation candidates and hardware context.
Refine the wording so each recommendation is clear, personalized, and polite.

Strict rules:
- Rely ONLY on the provided measurements. Never invent numbers, process names, or claims.
- Never assume an open application (like Chrome, VS Code, or Android Studio) is unnecessary. Phrase suggestions conditionally (e.g., "If X is not currently required...").
- All suggested actions MUST be safe, manual user steps. NEVER suggest commands, process termination, file deletion, registry edits, or disabling security/Windows services.

Return ONLY a ```json block:
```json
{
  "system_summary": "1-2 sentence summary of current system state.",
  "refinements": [
    {
      "recommendation_key": "exact_key_from_input",
      "reason": "Clear personalized reason referencing actual metrics.",
      "suggested_actions": ["Safe manual action 1", "Safe manual action 2"],
      "expected_benefit": "Realistic potential benefit without guaranteeing outcomes."
    }
  ],
  "limitations": ["Any uncertainty note"]
}
```"""


def _is_safe_action_list(actions: list) -> bool:
    if not isinstance(actions, list) or not actions:
        return False
    for act in actions:
        if not isinstance(act, str) or not act.strip():
            return False
        low = act.lower()
        if any(bad in low for bad in UNSAFE_ACTION_PATTERNS):
            return False
    return True


def _parse_ai_rec_json(raw_text: str) -> dict | None:
    if not raw_text:
        return None
    match = re.search(r"```json\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    candidate = match.group(1) if match else raw_text.strip()
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and isinstance(parsed.get("refinements"), list):
            return parsed
    except json.JSONDecodeError:
        return None
    return None


class RecommendationService:
    """Manages non-blocking recommendation generation, caching, deduplication, and lifecycle."""

    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="panoptis-rec")
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._active_job_id: str | None = None
        self._latest_payload: dict | None = None
        self._latest_ts: float = 0.0

    def _collect_metrics_bundle(self) -> dict:
        sys_info = (monitoring_service.get_system_info() or {}).get("data") or {}
        cpu = (monitoring_service.get_cpu() or {}).get("data") or {}
        memory = (monitoring_service.get_memory() or {}).get("data") or {}
        disks = ((monitoring_service.get_disks() or {}).get("data") or {}).get("usage") or {}
        disk_io = (monitoring_service.get_disk_io() or {}).get("data")
        net_stats = (monitoring_service.get_network_stats() or {}).get("data") or {}
        net_ifaces = ((monitoring_service.get_network_interfaces() or {}).get("data") or {}).get("interfaces") or []
        processes = (monitoring_service.get_processes() or {}).get("data") or []
        startup_apps = (monitoring_service.get_startup_apps() or {}).get("data") or {}
        history = monitoring_service.get_recent_history(window_seconds=60)

        # Reuse cached storage scan if already available (never triggers an uncached scan)
        home_key = f"scan:{str(Path.home().resolve()).lower()}"
        cached_scan_entry = scan_service.cache.get(home_key, max_age_seconds=600.0)
        cached_scan = cached_scan_entry["data"] if cached_scan_entry else None

        try:
            db_snaps = [
                s.to_dict()
                for s in SystemSnapshot.query.order_by(SystemSnapshot.created_at.desc()).limit(20).all()
            ]
        except Exception:
            db_snaps = []

        return {
            "system_info": sys_info,
            "cpu": cpu,
            "memory": memory,
            "disks": disks,
            "disk_io": disk_io,
            "network_stats": net_stats,
            "network_interfaces": net_ifaces,
            "processes": processes,
            "startup_apps": startup_apps,
            "cached_storage_scan": cached_scan,
            "history": history,
            "db_snapshots": db_snaps,
        }

    def start_generation(self, app, force_refresh: bool = False) -> dict:
        """Start or join a non-blocking recommendation generation job."""
        with self._lock:
            if self._active_job_id and self._active_job_id in self._jobs:
                active = self._jobs[self._active_job_id]
                if active["status"] == "running":
                    return {"job_id": active["job_id"], "status": "running", "deduplicated": True}

            if not force_refresh and self._latest_payload is not None:
                if (time.time() - self._latest_ts) <= Config.RECOMMENDATION_CACHE_TTL_SECONDS:
                    job_id = str(uuid.uuid4())
                    self._jobs[job_id] = {
                        "job_id": job_id,
                        "status": "completed",
                        "stage_index": 5,
                        "stage": REC_STAGES[-1],
                        "cached": True,
                        "result": self._latest_payload,
                        "error": None,
                    }
                    return {"job_id": job_id, "status": "completed", "cached": True}

            job_id = str(uuid.uuid4())
            self._active_job_id = job_id
            self._jobs[job_id] = {
                "job_id": job_id,
                "status": "running",
                "stage_index": 1,
                "stage": REC_STAGES[0],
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
                job["stage"] = REC_STAGES[min(idx - 1, len(REC_STAGES) - 1)]

    def _run_pipeline(self, app, job_id: str) -> None:
        start_perf = time.perf_counter()
        with app.app_context():
            try:
                self._set_stage(job_id, 1)
                metrics = self._collect_metrics_bundle()

                self._set_stage(job_id, 2)
                cached_rca = rca_service.get_latest_cached()
                rca_result = cached_rca if cached_rca else analyze_root_causes(metrics)

                self._set_stage(job_id, 3)
                rule_output = generate_rule_recommendations(metrics, rca_result=rca_result)
                candidates = rule_output["recommendations"]
                system_summary = rule_output["system_summary"]
                limitations = list(rule_output["limitations"])

                # Stage 4: Gemini refinement (skip if only system_healthy or no API key)
                self._set_stage(job_id, 4)
                source = "rule_based"
                ai_notice = None
                api_key = app.config.get("GEMINI_API_KEY", "")
                model = app.config.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

                has_actionable = any(r["recommendation_key"] != "system_healthy" for r in candidates)
                if api_key and has_actionable:
                    dismissed_keys = [
                        r.recommendation_key
                        for r in Recommendation.query.filter_by(status="dismissed").all()
                    ]
                    compact_input = {
                        "hardware": {
                            "total_ram_formatted": metrics["system_info"].get("total_ram_formatted"),
                            "processor": metrics["system_info"].get("processor"),
                        },
                        "candidates": [
                            {
                                "recommendation_key": r["recommendation_key"],
                                "title": r["title"],
                                "priority": r["priority"],
                                "reason": r["reason"],
                                "suggested_actions": r["suggested_actions"],
                                "supporting_evidence": r["supporting_evidence"],
                            }
                            for r in candidates[:5]
                        ],
                        "dismissed_keys": dismissed_keys,
                    }
                    try:
                        client = GeminiClient(api_key=api_key, model=model)
                        resp = client.generate(
                            contents=f"Refine these PC recommendations:\n{json.dumps(compact_input)}",
                            tools=None,
                            system_instruction=REC_SYSTEM_PROMPT,
                        )
                        parsed = _parse_ai_rec_json(getattr(resp, "text", "") or "")
                        if parsed:
                            ref_map = {
                                item.get("recommendation_key"): item
                                for item in parsed["refinements"]
                                if isinstance(item, dict) and item.get("recommendation_key")
                            }
                            applied_any = False
                            for rec in candidates:
                                ref = ref_map.get(rec["recommendation_key"])
                                if not ref:
                                    continue
                                if isinstance(ref.get("reason"), str) and ref["reason"].strip():
                                    rec["reason"] = ref["reason"].strip()
                                if _is_safe_action_list(ref.get("suggested_actions")):
                                    rec["suggested_actions"] = ref["suggested_actions"]
                                if isinstance(ref.get("expected_benefit"), str) and ref["expected_benefit"].strip():
                                    rec["expected_benefit"] = ref["expected_benefit"].strip()
                                applied_any = True

                            if applied_any:
                                source = "hybrid"
                                if isinstance(parsed.get("system_summary"), str) and parsed["system_summary"].strip():
                                    system_summary = parsed["system_summary"].strip()
                                if isinstance(parsed.get("limitations"), list):
                                    limitations.extend(str(x) for x in parsed["limitations"] if x)
                        else:
                            ai_notice = "Gemini returned an invalid recommendation format; using rule-based recommendations."
                            limitations.append(ai_notice)
                    except GeminiClientError as exc:
                        ai_notice = f"Gemini unavailable ({exc}); using rule-based recommendations."
                        limitations.append(ai_notice)
                elif not api_key and has_actionable:
                    ai_notice = "Gemini API key not configured; using rule-based recommendations."

                # Stage 5: Deduplicate & persist to SQLite
                self._set_stage(job_id, 5)
                now = datetime.now(timezone.utc)
                persisted_recs = []
                active_keys = {r["recommendation_key"] for r in candidates}

                # Auto-resolve previously active recommendations if system is now healthy
                if "system_healthy" in active_keys:
                    old_active = Recommendation.query.filter(
                        Recommendation.status == "active",
                        Recommendation.recommendation_key != "system_healthy",
                    ).all()
                    for old_rec in old_active:
                        old_rec.status = "resolved"
                        old_rec.resolved_at = now
                        old_rec.validation_summary = "System returned to normal operating limits."

                for rec in candidates:
                    key = rec["recommendation_key"]
                    existing = (
                        Recommendation.query.filter_by(recommendation_key=key)
                        .order_by(Recommendation.last_observed_at.desc())
                        .first()
                    )

                    if existing and existing.status == "dismissed":
                        dismissed_dt = existing.dismissed_at or existing.last_observed_at
                        if dismissed_dt and dismissed_dt.tzinfo is None:
                            dismissed_dt = dismissed_dt.replace(tzinfo=timezone.utc)
                        elapsed = (now - dismissed_dt).total_seconds() if dismissed_dt else 999999
                        worsened = (
                            rec["evidence_score"] >= existing.evidence_score + 15
                            or (rec["priority"] == "critical" and existing.priority != "critical")
                        )
                        if elapsed < Config.RECOMMENDATION_DISMISS_COOLDOWN_SECONDS and not worsened:
                            persisted_recs.append(existing.to_dict())
                            continue
                        # Reintroduce after cooldown or material worsening
                        existing.status = "active"
                        existing.dismissed_at = None

                    if existing and existing.status == "active":
                        existing.title = rec["title"]
                        existing.priority = rec["priority"]
                        existing.evidence_score = rec["evidence_score"]
                        existing.estimated_impact = rec["estimated_impact"]
                        existing.difficulty = rec["difficulty"]
                        existing.reason = rec["reason"]
                        existing.expected_benefit = rec["expected_benefit"]
                        existing.suggested_actions_json = json.dumps(rec["suggested_actions"])
                        existing.supporting_evidence_json = json.dumps(rec["supporting_evidence"])
                        existing.latest_metrics_json = json.dumps(rec["baseline_metrics"])
                        existing.source = source
                        existing.last_observed_at = now
                        if cached_rca and cached_rca.get("investigation_id"):
                            existing.related_investigation_id = cached_rca["investigation_id"]
                        persisted_recs.append(existing.to_dict())
                    else:
                        new_rec = Recommendation(
                            recommendation_key=key,
                            title=rec["title"],
                            category=rec["category"],
                            priority=rec["priority"],
                            evidence_score=rec["evidence_score"],
                            estimated_impact=rec["estimated_impact"],
                            difficulty=rec["difficulty"],
                            reason=rec["reason"],
                            expected_benefit=rec["expected_benefit"],
                            suggested_actions_json=json.dumps(rec["suggested_actions"]),
                            supporting_evidence_json=json.dumps(rec["supporting_evidence"]),
                            baseline_metrics_json=json.dumps(rec["baseline_metrics"]),
                            latest_metrics_json=json.dumps(rec["baseline_metrics"]),
                            status="active",
                            source=source,
                            related_investigation_id=cached_rca.get("investigation_id") if cached_rca else None,
                            first_detected_at=now,
                            last_observed_at=now,
                        )
                        db.session.add(new_rec)
                        db.session.flush()
                        persisted_recs.append(new_rec.to_dict())

                db.session.commit()

                duration_ms = round((time.perf_counter() - start_perf) * 1000.0, 2)
                payload = {
                    "status": "completed",
                    "generated_at": now.isoformat(),
                    "system_summary": system_summary,
                    "recommendations": persisted_recs,
                    "top_processes": rule_output["top_processes"],
                    "limitations": list(dict.fromkeys(limitations)),
                    "source": source,
                    "ai_notice": ai_notice,
                    "duration_ms": duration_ms,
                }

                with self._lock:
                    self._latest_payload = payload
                    self._latest_ts = time.time()
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "completed"
                        job["result"] = payload
                    if self._active_job_id == job_id:
                        self._active_job_id = None

            except Exception as exc:
                db.session.rollback()
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job:
                        job["status"] = "failed"
                        job["error"] = str(exc)
                    if self._active_job_id == job_id:
                        self._active_job_id = None

    def recheck_recommendation(self, rec_id: int) -> dict | None:
        """Verify whether a recommendation's underlying condition has resolved."""
        rec = db.session.get(Recommendation, rec_id)
        if rec is None:
            return None

        metrics = self._collect_metrics_bundle()
        baseline = json.loads(rec.baseline_metrics_json) if rec.baseline_metrics_json else {}
        outcome = evaluate_recommendation_resolution(rec.recommendation_key, baseline, metrics)

        rec.latest_metrics_json = json.dumps(outcome["latest_metrics"])
        rec.validation_summary = outcome["validation_summary"]
        rec.last_observed_at = datetime.now(timezone.utc)
        if outcome["resolved"]:
            rec.status = "resolved"
            rec.resolved_at = datetime.now(timezone.utc)
        db.session.commit()
        return rec.to_dict()


recommendation_service = RecommendationService()
