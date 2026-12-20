"""Automated tests for PANOPTIS Phase 5 AI tool registry and orchestrator."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest

from app import create_app
from config import Config
from backend.database.db import db
from backend.database.models import Investigation, InvestigationEvidence
from backend.ai.tool_definitions import TOOL_REGISTRY, execute_approved_tool, get_gemini_tools
from backend.ai.gemini_client import GeminiClientError
from backend.ai.agent import PanoptisAgent


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    GEMINI_API_KEY = "test-fake-key"


@pytest.fixture
def app_ctx():
    app = create_app(TestConfig)
    with app.app_context():
        yield app
        db.session.remove()
        db.drop_all()


def test_tool_registry_contains_approved_tools():
    assert "get_system_info" in TOOL_REGISTRY
    assert "get_disk_usage" in TOOL_REGISTRY
    assert "get_startup_apps" in TOOL_REGISTRY
    tools = get_gemini_tools()
    assert len(tools) == 1
    assert len(tools[0].function_declarations) == len(TOOL_REGISTRY)


def test_invalid_tool_rejection():
    res = execute_approved_tool("delete_all_files", {})
    assert res["ok"] is False
    assert "not in the approved" in res["error"]

    res_sub = execute_approved_tool("os.system", {"cmd": "dir"})
    assert res_sub["ok"] is False


def test_invalid_argument_rejection():
    res = execute_approved_tool("get_process_details", {"pid": "not_an_int"})
    assert res["ok"] is False
    assert "Invalid arguments" in res["error"]

    res_neg = execute_approved_tool("get_process_details", {"pid": -5})
    assert res_neg["ok"] is False


def test_missing_api_key_raises_clean_error(app_ctx):
    with patch.dict("os.environ", {"GEMINI_API_KEY": ""}, clear=False):
        with pytest.raises(GeminiClientError):
            PanoptisAgent(api_key="")


def test_agent_orchestrator_with_mocked_gemini(app_ctx):
    # First Gemini turn requests get_memory_usage; second turn returns final JSON report
    fc = SimpleNamespace(name="get_memory_usage", args={})
    first_resp = SimpleNamespace(
        function_calls=[fc],
        candidates=[SimpleNamespace(content=MagicMock())],
        text="",
    )
    second_resp = SimpleNamespace(
        function_calls=[],
        candidates=[],
        text='```json\n{"title": "RAM Check", "summary": "RAM is healthy.", "findings": ["Measured RAM"], "recommendations": [], "limitations": []}\n```',
    )

    with patch("backend.ai.agent.GeminiClient") as MockClient:
        instance = MockClient.return_value
        instance.generate.side_effect = [first_resp, second_resp]

        agent = PanoptisAgent(api_key="test-fake-key", model="gemini-2.5-flash")
        report = agent.investigate("What is consuming my RAM?")

        assert report["title"] == "RAM Check"
        assert "get_memory_usage" in report["tools_used"]
        assert len(report["evidence"]) == 1
        assert Investigation.query.count() == 1
        assert InvestigationEvidence.query.count() == 1
