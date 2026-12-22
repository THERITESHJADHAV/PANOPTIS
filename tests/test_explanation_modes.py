"""Automated tests for Global Beginner Mode & Technical Mode in PANOPTIS."""

import json
import time
import pytest

from app import create_app
from config import Config
from backend.database.db import db
from backend.database.models import Investigation
from backend.ai.explanation_service import (
    GLOSSARY,
    build_feature_explanation,
    derive_dual_rca_views,
    format_error_for_mode,
)


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "test-key"


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        with app.app_context():
            yield c
            db.session.remove()
            db.drop_all()


def test_default_mode_and_persistence(client):
    # Defaults to beginner
    r1 = client.get("/api/preferences/explanation-mode")
    assert r1.status_code == 200
    assert r1.get_json()["mode"] == "beginner"

    # Switch to technical
    r2 = client.post("/api/preferences/explanation-mode", json={"mode": "technical"})
    assert r2.status_code == 200
    assert r2.get_json()["mode"] == "technical"
    assert client.get("/api/preferences/explanation-mode").get_json()["mode"] == "technical"

    # Switch back to beginner
    r3 = client.post("/api/preferences/explanation-mode", json={"mode": "beginner"})
    assert r3.status_code == 200
    assert client.get("/api/preferences/explanation-mode").get_json()["mode"] == "beginner"

    # Reject invalid mode
    r_bad = client.post("/api/preferences/explanation-mode", json={"mode": "expert"})
    assert r_bad.status_code == 400


def test_glossary_has_required_terms(client):
    assert len(GLOSSARY) >= 26
    resp = client.get("/api/glossary")
    assert resp.status_code == 200
    data = resp.get_json()
    assert len(data["terms"]) >= 26
    for term in data["terms"]:
        assert term["beginner"]
        assert term["technical"]
    assert "memory" in data["feature_help"]
    assert "rca" in data["feature_help"]


def test_explanations_same_data_two_modes(client):
    synthetic_metrics = {
        "memory": {"percent": 94.0, "available_formatted": "900 MB", "used_formatted": "15.1 GB", "total_formatted": "16.0 GB"},
        "cpu": {"overall_percent": 92.0, "core_count_logical": 8},
        "cpu_info": {"logical_cores": 8},
        "disks": {"summary": {"percent": 91.0, "free_formatted": "8.0 GB", "total_formatted": "256.0 GB"}},
    }
    mem_exp = build_feature_explanation("memory", synthetic_metrics)
    assert mem_exp["value"] == 94.0
    assert mem_exp["severity"] == "critical"
    assert "temporary workspace" in mem_exp["beginner"]["explanation"].lower()
    assert "permanent storage" in mem_exp["beginner"]["why_it_matters"].lower()
    assert "physical ram" in mem_exp["technical"]["explanation"].lower()

    for feat in ["cpu", "memory", "storage", "processes", "network", "startup", "rca", "recommendations", "assistant", "history", "settings", "dashboard"]:
        r = client.get(f"/api/explanations/{feat}")
        assert r.status_code == 200
        payload = r.get_json()
        assert "beginner" in payload and "technical" in payload


def test_rca_and_history_dual_mode_views(client):
    report = {
        "primary_root_cause": {
            "category": "memory",
            "title": "Memory Pressure / RAM Contention",
            "severity": "critical",
            "evidence_score": 92,
            "explanation": "Physical memory is 94% utilized.",
        }
    }
    views = derive_dual_rca_views(report)
    assert "92" in views["beginner"]["score_label"]
    assert "92/100" in views["technical"]["score_label"]

    inv = Investigation(
        user_query="Why is my PC slow?",
        investigation_type="root_cause",
        title="RCA: Memory Pressure",
        status="completed",
        summary="Memory pressure detected.",
        report_json=json.dumps(report),
    )
    db.session.add(inv)
    db.session.commit()

    exp_resp = client.get(f"/api/investigations/{inv.id}/explanation")
    assert exp_resp.status_code == 200
    exp_views = exp_resp.get_json()["views"]
    assert "beginner" in exp_views and "technical" in exp_views


def test_error_formatting_and_all_pages_include_mode_toggle(client):
    assert "secret" not in format_error_for_mode("secret key missing at /etc/key", "beginner").lower()
    assert "Diagnostic error" in format_error_for_mode("timeout", "technical")

    for route in ["/", "/assistant", "/rca", "/recommendations", "/storage", "/performance", "/processes", "/startup", "/network", "/history", "/settings"]:
        html = client.get(route).get_data(as_text=True)
        assert "mode-btn-beginner" in html
        assert "mode-btn-technical" in html
        assert "mode.js" in html


def test_fast_path_assistant_respects_mode(client):
    r = client.post("/api/assistant/chat", json={"message": "How much RAM is available?", "explanation_mode": "technical"})
    assert r.status_code == 200
    data = r.get_json()
    assert data["explanation_mode"] == "technical"
    assert "views" in data
    assert "beginner" in data["views"] and "technical" in data["views"]
