"""Automated tests for PANOPTIS Flask API and page routes."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest

from app import create_app
from config import Config
from backend.database.db import db


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "sk-test-secret-1234567890"


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        with app.app_context():
            yield c
            db.session.remove()
            db.drop_all()


def test_pages_render_ok(client):
    for route in ["/", "/assistant", "/storage", "/performance", "/processes", "/startup", "/network", "/history", "/settings"]:
        resp = client.get(route)
        assert resp.status_code == 200


def test_system_endpoints(client):
    assert client.get("/api/health").get_json()["mode"] == "read-only"
    assert client.get("/api/system/info").status_code == 200
    assert client.get("/api/system/cpu").status_code == 200
    assert client.get("/api/system/memory").status_code == 200
    assert client.get("/api/system/disks").status_code == 200
    assert client.get("/api/system/startup").status_code == 200
    assert client.get("/api/system/network").status_code == 200


def test_storage_endpoint_rejects_invalid_path(client):
    resp = client.get("/api/storage/largest-files?path=Z:\\nonexistent_panoptis_dir")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_settings_never_exposes_plaintext_key(client):
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["gemini_configured"] is True
    assert "sk-test-secret-1234567890" not in str(data)
    assert "*" in data["gemini_key_masked"]


def test_assistant_and_history_lifecycle(client):
    # Empty message rejected
    assert client.post("/api/assistant/chat", json={"message": ""}).status_code == 400

    fc = SimpleNamespace(name="get_cpu_usage", args={})
    first_resp = SimpleNamespace(
        function_calls=[fc],
        candidates=[SimpleNamespace(content=MagicMock())],
        text="",
    )
    second_resp = SimpleNamespace(
        function_calls=[],
        candidates=[],
        text='```json\n{"title": "CPU Check", "summary": "CPU is normal.", "findings": ["Normal CPU"], "recommendations": [], "limitations": []}\n```',
    )

    with patch("backend.ai.agent.GeminiClient") as MockClient:
        MockClient.return_value.generate.side_effect = [first_resp, second_resp]
        chat_resp = client.post("/api/assistant/chat", json={"message": "Check CPU"})
        assert chat_resp.status_code == 200
        report = chat_resp.get_json()
        inv_id = report["investigation_id"]

    # Retrieve history list & detail
    list_resp = client.get("/api/history?q=CPU")
    assert list_resp.status_code == 200
    assert list_resp.get_json()["count"] == 1

    detail_resp = client.get(f"/api/history/{inv_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.get_json()["title"] == "CPU Check"

    # Delete history item
    del_resp = client.delete(f"/api/history/{inv_id}")
    assert del_resp.status_code == 200
    assert client.get(f"/api/history/{inv_id}").status_code == 404
