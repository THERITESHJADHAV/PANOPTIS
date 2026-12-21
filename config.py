"""Application configuration for PANOPTIS."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

# Load environment variables from .env if present
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration for the Flask application."""

    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "panoptis-dev-secret-key")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'panoptis.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Gemini AI settings
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    AI_MAX_TOOL_CALLS = int(os.getenv("AI_MAX_TOOL_CALLS", "6"))
    AI_REQUEST_TIMEOUT = int(os.getenv("AI_REQUEST_TIMEOUT", "45"))

    # Storage scan safety limits
    SCAN_MAX_DEPTH = 4
    SCAN_MAX_ENTRIES = 50000
    SCAN_TIMEOUT_SECONDS = 20

    # Root Cause Analysis (RCA) configurable thresholds
    RCA_CACHE_TTL_SECONDS = 15
    RCA_THRESHOLDS = {
        "cpu_high": 75.0,
        "cpu_critical": 90.0,
        "ram_high": 80.0,
        "ram_critical": 90.0,
        "ram_low_available_mb": 1500.0,
        "disk_space_high": 85.0,
        "disk_space_critical": 93.0,
        "disk_io_high_mb_s": 50.0,
        "disk_io_critical_mb_s": 120.0,
        "net_saturation_pct": 70.0,
        "net_high_mbps": 50.0,
        "sustained_ratio_min": 0.6,
        "min_history_samples": 5,
    }

    # AI Recommendation Engine settings
    RECOMMENDATION_CACHE_TTL_SECONDS = 20
    RECOMMENDATION_DISMISS_COOLDOWN_SECONDS = 600
    RECOMMENDATION_THRESHOLDS = {
        "ram_high": 80.0,
        "ram_critical": 90.0,
        "ram_low_available_mb": 1500.0,
        "cpu_high": 75.0,
        "cpu_critical": 90.0,
        "disk_space_high": 85.0,
        "disk_space_critical": 93.0,
        "disk_io_high_mb_s": 50.0,
        "net_high_mbps": 50.0,
        "hardware_upgrade_min_snapshots": 5,
        "hardware_upgrade_ram_ceiling_gb": 16.0,
    }
