"""Tests for CacheService, MonitoringService, ScanService, and fast-path AI."""

import threading
import time
from pathlib import Path
import pytest

from app import create_app
from config import Config
from backend.database.db import db
from backend.services.cache_service import CacheService
from backend.services.monitoring_service import monitoring_service
from backend.services.scan_service import ScanService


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


def test_cache_service_inflight_deduplication():
    cache = CacheService()
    calls = 0
    lock = threading.Lock()

    def slow_fetcher():
        nonlocal calls
        time.sleep(0.1)
        with lock:
            calls += 1
        return {"value": 42}

    results = []
    threads = [
        threading.Thread(
            target=lambda: results.append(cache.get_or_compute("k1", 5.0, slow_fetcher))
        )
        for _ in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert calls == 1
    assert len(results) == 5
    assert all(r["data"] == {"value": 42} for r in results)


def test_monitoring_service_idempotent_and_alive():
    monitoring_service.start()
    monitoring_service.start()  # Should not spawn a second thread
    assert monitoring_service.is_running()
    overhead = monitoring_service.get_self_overhead()
    assert overhead["monitor_alive"] is True
    assert overhead["rss_mb"] > 0


def test_scan_service_background_job_and_cache(tmp_path: Path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "file.bin").write_bytes(b"x" * 2048)

    svc = ScanService()
    job_start = svc.start_scan_job(str(tmp_path), limit=5)
    assert "job_id" in job_start

    # Poll until finished
    deadline = time.time() + 5.0
    job = None
    while time.time() < deadline:
        job = svc.get_job_status(job_start["job_id"])
        if job and job["status"] in ("completed", "failed"):
            break
        time.sleep(0.05)

    assert job is not None
    assert job["status"] == "completed"
    assert job["result"]["folders"][0]["size_bytes"] == 2048

    # Second call hits cache immediately
    second = svc.start_scan_job(str(tmp_path), limit=5)
    assert second["cached"] is True
    assert second["status"] == "completed"


def test_dashboard_snapshot_and_ai_fast_path(client):
    snap = client.get("/api/dashboard/snapshot")
    assert snap.status_code == 200
    data = snap.get_json()
    assert "cpu" in data and "memory" in data and "cache_meta" in data

    # Simple factual query answered locally without external Gemini call
    resp = client.post("/api/assistant/chat", json={"message": "How much RAM is available?"})
    assert resp.status_code == 200
    report = resp.get_json()
    assert report.get("fast_path") is True
    assert "get_memory_usage" in report["tools_used"]
