"""Dashboard and page rendering routes."""

from flask import Blueprint, jsonify, render_template

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def index():
    return render_template("dashboard.html", active_page="overview")


@dashboard_bp.route("/assistant")
def assistant_page():
    return render_template("assistant.html", active_page="assistant")


@dashboard_bp.route("/rca")
def rca_page():
    return render_template("rca.html", active_page="rca")


@dashboard_bp.route("/recommendations")
def recommendations_page():
    return render_template("recommendations.html", active_page="recommendations")


@dashboard_bp.route("/storage")
def storage_page():
    return render_template("storage.html", active_page="storage")


@dashboard_bp.route("/performance")
def performance_page():
    return render_template("performance.html", active_page="performance")


@dashboard_bp.route("/processes")
def processes_page():
    return render_template("processes.html", active_page="processes")


@dashboard_bp.route("/startup")
def startup_page():
    return render_template("startup.html", active_page="startup")


@dashboard_bp.route("/network")
def network_page():
    return render_template("network.html", active_page="network")


@dashboard_bp.route("/history")
def history_page():
    return render_template("history.html", active_page="history")


@dashboard_bp.route("/settings")
def settings_page():
    return render_template("settings.html", active_page="settings")


@dashboard_bp.route("/api/health")
def health_check():
    """Basic application health endpoint."""
    return jsonify({"status": "ok", "app": "PANOPTIS", "mode": "read-only"})
