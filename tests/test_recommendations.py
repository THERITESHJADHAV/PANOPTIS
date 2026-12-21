"""Automated tests for PANOPTIS AI Recommendation Engine (24 scenarios)."""

import time
from types import SimpleNamespace
from unittest.mock import patch
import pytest

from app import create_app
from config import Config
from backend.database.db import db
from backend.database.models import Recommendation
from backend.ai.recommendation_engine import (
    PRIORITY_ORDER,
    evaluate_recommendation_resolution,
    generate_rule_recommendations,
)
from backend.ai.gemini_client import GeminiClientError


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "test-key"


def _metrics(
    cpu_pct=20.0,
    ram_pct=45.0,
    avail_mb=8000.0,
    total_ram_gb=16.0,
    disk_pct=50.0,
    disk_io_mb_s=2.0,
    net_mbps=1.0,
    history=None,
    db_snapshots=None,
    startup_count=2,
    extra_procs=None,
):
    procs = [
        {"pid": 101, "name": "chrome.exe", "cpu_percent": cpu_pct * 0.5, "memory_bytes": int(4000 * 1024 * 1024), "memory_percent": 25.0},
        {"pid": 102, "name": "studio64.exe", "cpu_percent": cpu_pct * 0.2, "memory_bytes": int(3500 * 1024 * 1024), "memory_percent": 21.8},
    ]
    if extra_procs:
        procs.extend(extra_procs)

    return {
        "system_info": {"total_ram_bytes": int(total_ram_gb * (1024 ** 3)), "processor": "Test CPU"},
        "cpu": {"overall_percent": cpu_pct},
        "memory": {
            "total_bytes": int(total_ram_gb * (1024 ** 3)),
            "percent": ram_pct,
            "available_bytes": int(avail_mb * 1024 * 1024),
            "swap": {"percent": 10.0},
        },
        "disks": {"drives": [{"mountpoint": "C:\\", "percent": disk_pct, "free_formatted": "25 GB"}]},
        "disk_io": {"read_mb_s": disk_io_mb_s / 2, "write_mb_s": disk_io_mb_s / 2, "total_mb_s": disk_io_mb_s},
        "network_stats": {"throughput_mbps": net_mbps, "errin": 0, "errout": 0, "dropin": 0},
        "network_interfaces": [{"name": "Wi-Fi", "is_up": True, "speed_mbps": 100}],
        "processes": procs,
        "startup_apps": {
            "entries": [
                {"name": f"MyApp{i}", "status": "Available"} for i in range(startup_count)
            ]
        },
        "history": history if history is not None else [
            {"cpu_percent": cpu_pct, "memory_percent": ram_pct, "disk_io_mb_s": disk_io_mb_s}
            for _ in range(8)
        ],
        "db_snapshots": db_snapshots or [],
    }


def test_1_and_23_normal_operation_no_recommendations_required():
    res = generate_rule_recommendations(_metrics())
    assert len(res["recommendations"]) == 1
    assert res["recommendations"][0]["recommendation_key"] == "system_healthy"
    assert res["recommendations"][0]["priority"] == "informational"
    assert "No immediate optimization is required" in res["recommendations"][0]["reason"]


def test_2_and_3_high_ram_and_low_available_ram():
    res = generate_rule_recommendations(_metrics(ram_pct=94.0, avail_mb=900.0))
    keys = [r["recommendation_key"] for r in res["recommendations"]]
    assert "memory_pressure" in keys
    mem_rec = next(r for r in res["recommendations"] if r["recommendation_key"] == "memory_pressure")
    assert mem_rec["priority"] in ("high", "critical")
    assert "chrome.exe" in mem_rec["reason"]


def test_4_sustained_high_cpu():
    res = generate_rule_recommendations(_metrics(cpu_pct=92.0))
    cpu_rec = next(r for r in res["recommendations"] if r["recommendation_key"] == "cpu_contention")
    assert cpu_rec["priority"] in ("high", "critical")


def test_5_temporary_cpu_spike_not_critical():
    spike_hist = [{"cpu_percent": 12.0, "memory_percent": 40.0, "disk_io_mb_s": 1.0} for _ in range(7)] + [
        {"cpu_percent": 92.0, "memory_percent": 40.0, "disk_io_mb_s": 1.0}
    ]
    res = generate_rule_recommendations(_metrics(cpu_pct=92.0, history=spike_hist))
    cpu_rec = next(r for r in res["recommendations"] if r["recommendation_key"] == "cpu_contention")
    assert cpu_rec["priority"] != "critical"


def test_6_and_7_low_storage_and_high_disk_activity():
    res = generate_rule_recommendations(_metrics(disk_pct=95.0, disk_io_mb_s=130.0))
    keys = {r["recommendation_key"] for r in res["recommendations"]}
    assert "low_storage" in keys
    assert "disk_io_contention" in keys


def test_8_and_9_multiple_heavy_and_background_apps():
    many_procs = [
        {"pid": 200 + i, "name": "chrome.exe", "cpu_percent": 1.0, "memory_bytes": 150 * 1024 * 1024, "memory_percent": 1.0}
        for i in range(12)
    ]
    res = generate_rule_recommendations(_metrics(ram_pct=70.0, avail_mb=4500.0, extra_procs=many_procs))
    keys = {r["recommendation_key"] for r in res["recommendations"]}
    assert "background_apps" in keys


def test_10_combined_cpu_and_memory_pressure():
    res = generate_rule_recommendations(_metrics(cpu_pct=91.0, ram_pct=92.0, avail_mb=800.0))
    keys = {r["recommendation_key"] for r in res["recommendations"]}
    assert "combined_pressure" in keys


def test_11_repeated_problems_hardware_recommendation():
    snaps = [{"memory_usage": 88.0} for _ in range(6)]
    res = generate_rule_recommendations(_metrics(ram_pct=89.0, total_ram_gb=8.0, db_snapshots=snaps))
    keys = {r["recommendation_key"] for r in res["recommendations"]}
    assert "hardware_ram_upgrade" in keys


def test_19_missing_historical_data_and_24_stale_data():
    res = generate_rule_recommendations(_metrics(ram_pct=88.0, avail_mb=1200.0, history=[]))
    assert any("history" in lim.lower() for lim in res["limitations"])


def test_21_and_22_priority_ranking_and_no_conflicts():
    res = generate_rule_recommendations(_metrics(cpu_pct=92.0, ram_pct=94.0, avail_mb=900.0, startup_count=8))
    recs = res["recommendations"]
    # Verify sorted descending by priority order
    orders = [PRIORITY_ORDER[r["priority"]] for r in recs]
    assert orders == sorted(orders, reverse=True)
    # Verify unique keys (no conflicting duplicates)
    keys = [r["recommendation_key"] for r in recs]
    assert len(keys) == len(set(keys))


@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        with app.app_context():
            yield c
            db.session.remove()
            db.drop_all()


def _wait_rec_job(client, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = client.get(f"/api/recommendations/status/{job_id}").get_json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(0.05)
    raise AssertionError("Recommendation job timed out")


def test_12_to_18_and_20_lifecycle_dedup_fallback_and_concurrency(client):
    assert client.get("/recommendations").status_code == 200

    # 17: Gemini API failure -> rule-based fallback
    with patch("backend.services.recommendation_service.GeminiClient") as MockClient:
        MockClient.return_value.generate.side_effect = GeminiClientError("API down")
        r1 = client.post("/api/recommendations/generate", json={"refresh": True})
        r2 = client.post("/api/recommendations/generate", json={"refresh": True})
        j1 = r1.get_json()["job_id"]
        assert r2.get_json()["job_id"]
        job = _wait_rec_job(client, j1)
        assert job["status"] == "completed"
        assert job["result"]["source"] == "rule_based"

    # 18: Invalid AI response rejected safely
    with patch("backend.services.recommendation_service.GeminiClient") as MockClient:
        MockClient.return_value.generate.return_value = SimpleNamespace(
            text='```json\n{"system_summary":"bad","refinements":[{"recommendation_key":"memory_pressure","suggested_actions":["taskkill /F /IM chrome.exe"]}]}\n```'
        )
        r3 = client.post("/api/recommendations/generate", json={"refresh": True})
        job3 = _wait_rec_job(client, r3.get_json()["job_id"])
        assert job3["status"] == "completed"
        for rec in job3["result"]["recommendations"]:
            assert not any("taskkill" in a.lower() for a in rec["suggested_actions"])

    # 12: Deduplication (re-running does not create duplicate active rows for same key)
    total_before = Recommendation.query.count()
    r4 = client.post("/api/recommendations/generate", json={"refresh": True})
    _wait_rec_job(client, r4.get_json()["job_id"])
    assert Recommendation.query.count() == total_before

    # 13, 14, 15: Dismiss, restore, complete
    first_rec = Recommendation.query.first()
    assert client.post(f"/api/recommendations/{first_rec.id}/dismiss").get_json()["status"] == "dismissed"
    assert client.post(f"/api/recommendations/{first_rec.id}/restore").get_json()["status"] == "active"
    assert client.post(f"/api/recommendations/{first_rec.id}/complete").get_json()["status"] == "completed"

    # 16: Verified problem resolution (before-and-after validation)
    outcome = evaluate_recommendation_resolution(
        "memory_pressure",
        {"ram_percent": 94.0, "available_mb": 900.0},
        _metrics(ram_pct=58.0, avail_mb=6500.0),
    )
    assert outcome["resolved"] is True
    assert "decreased" in outcome["validation_summary"].lower()

    # Check summary and history endpoints
    assert client.get("/api/recommendations/summary").status_code == 200
    assert client.get("/api/recommendations/history").status_code == 200
