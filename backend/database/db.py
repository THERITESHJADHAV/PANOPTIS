"""SQLAlchemy database instance and initialization helper."""

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def init_db(app) -> None:
    """Bind SQLAlchemy to the Flask app and create all tables if missing."""
    db.init_app(app)
    with app.app_context():
        # Import models so SQLAlchemy registers all metadata before create_all
        from backend.database import models  # noqa: F401
        db.create_all()
