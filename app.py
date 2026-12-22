"""Main entry point for the PANOPTIS Flask application."""

from pathlib import Path
from flask import Flask
from config import Config, INSTANCE_DIR
from backend.database.db import init_db
from backend.services.monitoring_service import monitoring_service
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.system_routes import system_bp
from backend.routes.assistant_routes import assistant_bp
from backend.routes.explanation_routes import explanation_bp
from backend.routes.history_routes import history_bp
from backend.routes.rca_routes import rca_bp
from backend.routes.recommendation_routes import recommendations_bp
from backend.routes.settings_routes import settings_bp


def create_app(config_class=Config) -> Flask:
    """Create and configure the Flask application instance."""
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

    app = Flask(
        __name__,
        template_folder=str(Path(__file__).resolve().parent / "frontend" / "templates"),
        static_folder=str(Path(__file__).resolve().parent / "frontend" / "static"),
        instance_path=str(INSTANCE_DIR),
    )
    app.config.from_object(config_class)

    # Initialize SQLite database
    init_db(app)

    # Start shared background monitoring service once
    monitoring_service.start()

    # Register blueprints
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(assistant_bp)
    app.register_blueprint(explanation_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(rca_bp)
    app.register_blueprint(recommendations_bp)
    app.register_blueprint(settings_bp)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
