"""Automated tests for PANOPTIS Phase 3 SQLite database models."""

import json
import pytest
from app import create_app
from config import Config
from backend.database.db import db
from backend.database.models import (
    Investigation,
    InvestigationEvidence,
    ChatMessage,
    SystemSnapshot,
    ApplicationSetting,
)


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


@pytest.fixture
def app_ctx():
    app = create_app(TestConfig)
    with app.app_context():
        yield app
        db.session.remove()
        db.drop_all()


def test_investigation_and_evidence_persistence(app_ctx):
    inv = Investigation(
        user_query="Why is my C drive full?",
        investigation_type="storage",
        title="C Drive Storage Investigation",
        status="completed",
        summary="Downloads folder consumes 18 GB.",
        report_json=json.dumps({"findings": ["Downloads is 18 GB"]}),
    )
    db.session.add(inv)
    db.session.flush()

    ev = InvestigationEvidence(
        investigation_id=inv.id,
        tool_name="get_disk_usage",
        evidence_json=json.dumps({"percent": 89.2}),
    )
    db.session.add(ev)
    db.session.commit()

    fetched = db.session.get(Investigation, inv.id)
    assert fetched is not None
    assert fetched.title == "C Drive Storage Investigation"
    details = fetched.to_dict(include_details=True)
    assert len(details["evidence"]) == 1
    assert details["evidence"][0]["tool_name"] == "get_disk_usage"

    # Deleting investigation cascades to evidence
    db.session.delete(fetched)
    db.session.commit()
    assert InvestigationEvidence.query.count() == 0


def test_chat_snapshot_and_settings_models(app_ctx):
    msg = ChatMessage(conversation_id="conv-1", role="user", message="Check RAM")
    snap = SystemSnapshot(cpu_usage=18.5, memory_usage=64.0, disk_usage=71.2)
    setting = ApplicationSetting(setting_name="refresh_interval", setting_value="5000")

    db.session.add_all([msg, snap, setting])
    db.session.commit()

    assert ChatMessage.query.filter_by(conversation_id="conv-1").count() == 1
    assert SystemSnapshot.query.first().memory_usage == 64.0
    assert ApplicationSetting.query.filter_by(setting_name="refresh_interval").first().setting_value == "5000"
