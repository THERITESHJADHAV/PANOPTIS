"""SQLAlchemy database models for PANOPTIS."""

from datetime import datetime, timezone
import json
from backend.database.db import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Investigation(db.Model):
    """Stores an AI or diagnostic investigation session."""

    __tablename__ = "investigations"

    id = db.Column(db.Integer, primary_key=True)
    user_query = db.Column(db.Text, nullable=False)
    investigation_type = db.Column(db.String(64), nullable=False, default="general", index=True)
    title = db.Column(db.String(200), nullable=False, default="System Investigation")
    status = db.Column(db.String(32), nullable=False, default="completed")
    summary = db.Column(db.Text, nullable=False, default="")
    report_json = db.Column(db.Text, nullable=True)
    primary_root_cause = db.Column(db.String(200), nullable=True)
    severity = db.Column(db.String(32), nullable=True)
    evidence_score = db.Column(db.Integer, nullable=True)
    duration_ms = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow, index=True)

    evidence_items = db.relationship(
        "InvestigationEvidence",
        backref="investigation",
        cascade="all, delete-orphan",
        lazy=True,
    )

    def to_dict(self, include_details: bool = False) -> dict:
        data = {
            "id": self.id,
            "user_query": self.user_query,
            "investigation_type": self.investigation_type,
            "title": self.title,
            "status": self.status,
            "summary": self.summary,
            "primary_root_cause": self.primary_root_cause,
            "severity": self.severity,
            "evidence_score": self.evidence_score,
            "duration_ms": self.duration_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_details:
            try:
                data["report"] = json.loads(self.report_json) if self.report_json else {}
            except json.JSONDecodeError:
                data["report"] = {}
            data["evidence"] = [item.to_dict() for item in self.evidence_items]
        return data


class InvestigationEvidence(db.Model):
    """Stores raw JSON evidence returned by a diagnostic tool during an investigation."""

    __tablename__ = "investigation_evidence"

    id = db.Column(db.Integer, primary_key=True)
    investigation_id = db.Column(
        db.Integer, db.ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False
    )
    tool_name = db.Column(db.String(100), nullable=False)
    evidence_json = db.Column(db.Text, nullable=False)
    collected_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    def to_dict(self) -> dict:
        try:
            parsed = json.loads(self.evidence_json)
        except json.JSONDecodeError:
            parsed = {"raw": self.evidence_json}
        return {
            "id": self.id,
            "investigation_id": self.investigation_id,
            "tool_name": self.tool_name,
            "evidence": parsed,
            "collected_at": self.collected_at.isoformat() if self.collected_at else None,
        }


class ChatMessage(db.Model):
    """Stores conversational messages between the user and PANOPTIS."""

    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.String(64), nullable=False, index=True)
    role = db.Column(db.String(20), nullable=False)  # 'user' or 'assistant'
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "message": self.message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SystemSnapshot(db.Model):
    """Stores periodic CPU, memory, and disk usage snapshots for historical comparison."""

    __tablename__ = "system_snapshots"

    id = db.Column(db.Integer, primary_key=True)
    cpu_usage = db.Column(db.Float, nullable=False)
    memory_usage = db.Column(db.Float, nullable=False)
    disk_usage = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "cpu_usage": self.cpu_usage,
            "memory_usage": self.memory_usage,
            "disk_usage": self.disk_usage,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ApplicationSetting(db.Model):
    """Stores non-sensitive application preferences."""

    __tablename__ = "application_settings"

    id = db.Column(db.Integer, primary_key=True)
    setting_name = db.Column(db.String(100), unique=True, nullable=False)
    setting_value = db.Column(db.Text, nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "setting_name": self.setting_name,
            "setting_value": self.setting_value,
        }


class Recommendation(db.Model):
    """Stores deduplicated AI/rule-based recommendations and their lifecycle status."""

    __tablename__ = "recommendations"

    id = db.Column(db.Integer, primary_key=True)
    recommendation_key = db.Column(db.String(100), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(64), nullable=False, index=True)
    priority = db.Column(db.String(32), nullable=False, index=True)
    evidence_score = db.Column(db.Integer, nullable=False, default=0)
    estimated_impact = db.Column(db.String(32), nullable=False, default="medium")
    difficulty = db.Column(db.String(32), nullable=False, default="easy")
    reason = db.Column(db.Text, nullable=False, default="")
    expected_benefit = db.Column(db.Text, nullable=False, default="")
    suggested_actions_json = db.Column(db.Text, nullable=False, default="[]")
    supporting_evidence_json = db.Column(db.Text, nullable=False, default="[]")
    baseline_metrics_json = db.Column(db.Text, nullable=True)
    latest_metrics_json = db.Column(db.Text, nullable=True)
    validation_summary = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(32), nullable=False, default="active", index=True)
    source = db.Column(db.String(32), nullable=False, default="rule_based")
    related_investigation_id = db.Column(
        db.Integer, db.ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True
    )
    first_detected_at = db.Column(db.DateTime, nullable=False, default=_utcnow)
    last_observed_at = db.Column(db.DateTime, nullable=False, default=_utcnow)
    completed_at = db.Column(db.DateTime, nullable=True)
    dismissed_at = db.Column(db.DateTime, nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self) -> dict:
        def _load(raw, fallback):
            if not raw:
                return fallback
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return fallback

        return {
            "id": self.id,
            "recommendation_key": self.recommendation_key,
            "title": self.title,
            "category": self.category,
            "priority": self.priority,
            "evidence_score": self.evidence_score,
            "estimated_impact": self.estimated_impact,
            "difficulty": self.difficulty,
            "reason": self.reason,
            "expected_benefit": self.expected_benefit,
            "suggested_actions": _load(self.suggested_actions_json, []),
            "supporting_evidence": _load(self.supporting_evidence_json, []),
            "baseline_metrics": _load(self.baseline_metrics_json, {}),
            "latest_metrics": _load(self.latest_metrics_json, {}),
            "validation_summary": self.validation_summary,
            "status": self.status,
            "source": self.source,
            "related_investigation_id": self.related_investigation_id,
            "first_detected_at": self.first_detected_at.isoformat() if self.first_detected_at else None,
            "last_observed_at": self.last_observed_at.isoformat() if self.last_observed_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "dismissed_at": self.dismissed_at.isoformat() if self.dismissed_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "views": {
                "beginner": {
                    "title": self.title,
                    "reason": self.reason,
                    "expected_benefit": self.expected_benefit,
                    "priority_label": {
                        "critical": "Urgent",
                        "high": "Important",
                        "medium": "Helpful",
                        "low": "Optional",
                        "informational": "All Good",
                    }.get(self.priority, self.priority),
                },
                "technical": {
                    "title": self.title,
                    "reason": f"{self.reason} [Category: {self.category} | Evidence Score: {self.evidence_score}/100 | Source: {self.source}]",
                    "expected_benefit": f"{self.expected_benefit} (Estimated impact: {self.estimated_impact}, Difficulty: {self.difficulty})",
                    "priority_label": self.priority.upper(),
                },
            },
        }
