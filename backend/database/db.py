"""SQLAlchemy database instance, initialization, and safe schema migration."""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()


def _ensure_rca_columns() -> None:
    """Safely add RCA columns to existing SQLite investigations table if missing."""
    try:
        rows = db.session.execute(text("PRAGMA table_info(investigations)")).fetchall()
        existing = {row[1] for row in rows}
        migrations = {
            "primary_root_cause": "ALTER TABLE investigations ADD COLUMN primary_root_cause VARCHAR(200)",
            "severity": "ALTER TABLE investigations ADD COLUMN severity VARCHAR(32)",
            "evidence_score": "ALTER TABLE investigations ADD COLUMN evidence_score INTEGER",
            "duration_ms": "ALTER TABLE investigations ADD COLUMN duration_ms FLOAT",
        }
        for col, sql in migrations.items():
            if col not in existing:
                db.session.execute(text(sql))
        db.session.commit()
    except Exception:
        db.session.rollback()


def init_db(app) -> None:
    """Bind SQLAlchemy to the Flask app, create tables, and apply safe migrations."""
    db.init_app(app)
    with app.app_context():
        from backend.database import models  # noqa: F401
        db.create_all()
        _ensure_rca_columns()
