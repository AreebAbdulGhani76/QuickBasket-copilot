"""Setup tests (TECH-REQUIREMENTS S4, S6, S7). They never call the real model."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from copilot import config
from tests.fakes import FakeChatModel, tool_call

DATA = Path(__file__).resolve().parent.parent / "data"


def test_S7a_data_files_load() -> None:
    orders = json.loads((DATA / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((DATA / "products.json").read_text(encoding="utf-8"))
    policies = (DATA / "policies.md").read_text(encoding="utf-8")
    assert len(orders) == 25
    assert len(products) == 20
    assert "Refunds" in policies


def test_S7b_fake_model_calls_a_tool_inside_an_agent() -> None:
    seen: list[str] = []

    @tool
    def ping(text: str) -> str:
        """Answer pong with the text."""
        seen.append(text)
        return f"pong: {text}"

    model = FakeChatModel(responses=[tool_call("ping", text="hello"), "All done."])
    agent = create_agent(model, [ping])
    result = agent.invoke({"messages": [HumanMessage("Please ping hello")]})

    assert seen == ["hello"]  # the tool really ran
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages[0].content == "pong: hello"
    assert result["messages"][-1].content == "All done."
    assert len(model.calls) == 2
    assert any(isinstance(m, ToolMessage) for m in model.calls[1])  # model saw the result
    assert model.bound_tool_names == ["ping"]


def test_S7c_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORE_TODAY", "2027-01-05")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "3")
    assert config.store_today() == "2027-01-05"
    assert config.requests_per_minute() == 3


def test_S7d_store_today_defaults_to_21_december(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STORE_TODAY", raising=False)
    assert config.store_today() == "2026-12-21"


def test_S4a_missing_key_stops_with_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    with pytest.raises(SystemExit) as stop:
        config.get_model()
    assert "GOOGLE_API_KEY" in str(stop.value)


def test_S4b_missing_model_stops_with_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.delenv("MODEL", raising=False)
    with pytest.raises(SystemExit) as stop:
        config.get_model()
    assert "MODEL" in str(stop.value)


def test_S4c_model_has_a_rate_limiter_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    model = config.get_model()  # builds the model only, makes no call
    assert model.rate_limiter is not None
    assert model.rate_limiter.requests_per_second == pytest.approx(0.1)
