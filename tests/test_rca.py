"""Automated tests for PANOPTIS AI Root Cause Analysis (RCA)."""

import time
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from app import create_app
from config import Config
from backend.database.db import db
from backend.database.models import Investigation
from backend.ai.rca_engine import analyze_root_causes
from backend.ai.gemini_client import GeminiClientError


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "test-key"


def _base_metrics(
    cpu_pct=20.0,
    ram_pct=45.0,
    avail_mb=8000.0,
    disk_pct=50.0,
    disk_io_mb_s=2.0,
    net_mbps=1.0,
    history=None,
):
    return {
        "cpu": {"overall_percent": cpu_pct},
        "memory": {
            "percent": ram_pct,
            "available_bytes": int(avail_mb * 1024 * 1024),
            "swap": {"percent": 10.0},
        },
        "disks": {
            "drives": [
                {"mountpoint": "C:\\", "percent": disk_pct, "free_formatted": "100 GB"}
            ]
        },
        "disk_io": {"read_mb_s": disk_io_mb_s / 2, "write_mb_s": disk_io_mb_s / 2, "total_mb_s": disk_io_mb_s},
        "network_stats": {"throughput_mbps": net_mbps, "errin": 0, "errout": 0, "dropin": 0},
        "network_interfaces": [{"name": "Wi-Fi", "is_up": True, "speed_mbps": 100}],
        "processes": [
            {"pid": 101, "name": "chrome.exe", "cpu_percent": cpu_pct * 0.6, "memory_bytes": int(4000 * 1024 * 1024), "memory_percent": 25.0},
            {"pid": 102, "name": "code.exe", "cpu_percent": cpu_pct * 0.2, "memory_bytes": int(2000 * 1024 * 1024), "memory_percent": 12.5},
        ],
        "startup_apps": {"entries": []},
        "history": history if history is not None else [
            {"cpu_percent": cpu_pct, "memory_percent": ram_pct, "disk_io_mb_s": disk_io_mb_s}
            for _ in range(8)
        ],
        "db_snapshots": [],
    }


def test_1_normal_operation():
    res = analyze_root_causes(_base_metrics())
    assert res["primary_root_cause"]["category"] == "insufficient_evidence"
    assert res["primary_root_cause"]["severity"] == "normal"
    assert "No clear performance bottleneck" in res["summary"]


def test_2_high_cpu_usage():
    res = analyze_root_causes(_base_metrics(cpu_pct=93.0))
    assert res["primary_root_cause"]["category"] == "cpu"
    assert res["primary_root_cause"]["severity"] == "critical"


def test_3_high_ram_usage():
    res = analyze_root_causes(_base_metrics(ram_pct=94.0, avail_mb=900.0))
    assert res["primary_root_cause"]["category"] == "memory"
    assert res["primary_root_cause"]["severity"] == "critical"
    assert res["primary_root_cause"]["evidence_score"] >= 85


def test_4_high_disk_activity():
    res = analyze_root_causes(_base_metrics(disk_io_mb_s=140.0))
    assert res["primary_root_cause"]["category"] == "disk"
    assert res["primary_root_cause"]["evidence_score"] >= 65


def test_5_low_available_storage():
    res = analyze_root_causes(_base_metrics(disk_pct=96.0))
    assert res["primary_root_cause"]["category"] == "disk"
    assert res["primary_root_cause"]["severity"] in ("high", "critical")


def test_6_combined_cpu_and_ram():
    res = analyze_root_causes(_base_metrics(cpu_pct=91.0, ram_pct=92.0, avail_mb=800.0))
    categories = [c["category"] for c in res["candidates"]]
    assert "combined" in categories
    assert "cpu" in categories
    assert "memory" in categories


def test_7_combined_memory_and_disk_activity():
    res = analyze_root_causes(_base_metrics(ram_pct=94.0, avail_mb=900.0, disk_io_mb_s=90.0))
    assert res["primary_root_cause"]["category"] == "combined"
    assert "memory" in res["primary_root_cause"]["title"].lower()


def test_8_and_9_temporary_spike_vs_sustained_pressure():
    spike_hist = [{"cpu_percent": 15.0, "memory_percent": 40.0, "disk_io_mb_s": 1.0} for _ in range(7)] + [
        {"cpu_percent": 92.0, "memory_percent": 40.0, "disk_io_mb_s": 1.0}
    ]
    spike_res = analyze_root_causes(_base_metrics(cpu_pct=92.0, history=spike_hist))

    sustained_hist = [{"cpu_percent": 92.0, "memory_percent": 40.0, "disk_io_mb_s": 1.0} for _ in range(8)]
    sustained_res = analyze_root_causes(_base_metrics(cpu_pct=92.0, history=sustained_hist))

    assert spike_res["primary_root_cause"]["evidence_score"] < sustained_res["primary_root_cause"]["evidence_score"]
    assert spike_res["primary_root_cause"]["severity"] != "critical"
    assert sustained_res["primary_root_cause"]["severity"] == "critical"


def test_10_missing_historical_data():
    res = analyze_root_causes(_base_metrics(ram_pct=88.0, avail_mb=1200.0, history=[]))
    assert any("history" in lim.lower() for lim in res["limitations"])


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        with app.app_context():
            yield c
            db.session.remove()
            db.drop_all()


def _wait_for_rca_job(client, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/rca/status/{job_id}")
        data = resp.get_json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(0.05)
    raise AssertionError("RCA job timed out")


def test_11_gemini_api_failure_fallback(client):
    with patch("backend.services.rca_service.GeminiClient") as MockClient:
        MockClient.return_value.generate.side_effect = GeminiClientError("API timeout")
        start = client.post("/api/rca/analyze", json={"refresh": True})
        assert start.status_code in (200, 202)
        job = _wait_for_rca_job(client, start.get_json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["ai_used"] is False
        assert job["result"]["explanation_source"] == "rule_based_fallback"
        assert Investigation.query.filter_by(investigation_type="root_cause").count() >= 1


def test_12_invalid_ai_response_fallback(client):
    with patch("backend.services.rca_service.GeminiClient") as MockClient:
        MockClient.return_value.generate.return_value = SimpleNamespace(text="not valid json at all")
        start = client.post("/api/rca/analyze", json={"refresh": True})
        job = _wait_for_rca_job(client, start.get_json()["job_id"])
        assert job["status"] == "completed"
        assert job["result"]["ai_used"] is False


def test_13_concurrent_requests_and_page_render(client):
    assert client.get("/rca").status_code == 200
    with patch("backend.services.rca_service.GeminiClient") as MockClient:
        MockClient.return_value.generate.return_value = SimpleNamespace(
            text='```json\n{"summary":"Normal","primary_explanation":"All good","contributing_factors":[],"recommendations":[],"limitations":[]}\n```'
        )
        r1 = client.post("/api/rca/analyze", json={"refresh": True})
        r2 = client.post("/api/rca/analyze", json={"refresh": True})
        j1 = r1.get_json()["job_id"]
        j2 = r2.get_json()["job_id"]
        # Either deduplicated to same running job_id or completed quickly
        assert j1 and j2
        res1 = _wait_for_rca_job(client, j1)
        assert res1["status"] == "completed"
        assert res1["result"]["duration_ms"] < 2000
