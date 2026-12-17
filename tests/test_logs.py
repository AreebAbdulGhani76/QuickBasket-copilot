"""Tests for Feature 2: logs (L1 to L8). Log files live in pytest's tmp_path."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage

from copilot.agent import build_agent
from copilot.logs import format_last_lines, log_event, summarize_logs
from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call


def read_log(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_L1a_one_json_line_per_event(tmp_path: Path) -> None:
    path = tmp_path / "logs" / "copilot.jsonl"  # the folder does not exist yet
    log_event(str(path), "message_in", thread_id="t-1", text="hi", chars=2)
    log_event(str(path), "message_out", thread_id="t-1", text="hello")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert [json.loads(line)["event"] for line in lines] == ["message_in", "message_out"]


def test_L2a_line_has_time_level_event_thread(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    written = log_event(str(path), "message_in", thread_id="t-1", text="hi", chars=2)
    line = read_log(path)[0]
    assert line == written
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", line["time"])
    assert line["level"] == "INFO"
    assert line["event"] == "message_in"
    assert line["thread_id"] == "t-1"
    error = log_event(str(path), "error", level="ERROR", where="cli", error="boom")
    assert error["level"] == "ERROR"
    assert "thread_id" not in error


def test_L3a_chat_logs_in_tool_out_in_order(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), "On the way."])
    agent = build_agent(model, Store(today="2026-12-21"), log_path=str(path))
    agent.invoke({"messages": [HumanMessage("Where is qb1005?")]}, {"configurable": {"thread_id": "chat-9"}})
    lines = read_log(path)
    assert [line["event"] for line in lines] == ["message_in", "tool_call", "message_out"]
    assert all(line["thread_id"] == "chat-9" for line in lines)
    assert lines[0]["text"] == "Where is qb1005?"
    assert lines[2]["text"] == "On the way."


def test_L4a_nested_personal_data_masked(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    log_event(
        str(path),
        "tool_call",
        thread_id="t-1",
        tool="create_ticket",
        args={"summary": "Call me on 0300-1234567", "extra": ["mail a@example.com", {"cnic": "42101-1234567-1"}]},
        ok=True,
        ms=3,
    )
    raw = path.read_text(encoding="utf-8")
    assert "1234567" not in raw
    assert "a@example.com" not in raw
    assert "[PHONE]" in raw and "[EMAIL]" in raw and "[CNIC]" in raw


def test_L4b_text_cut_to_500(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    line = log_event(str(path), "message_in", thread_id="t-1", text="a" * 800, chars=800)
    assert len(line["text"]) <= 500
    assert line["chars"] == 800


def test_L4c_api_key_never_logged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "AIzaFAKE-test-key-123456")
    path = tmp_path / "copilot.jsonl"
    log_event(str(path), "error", level="ERROR", where="config", error="bad key AIzaFAKE-test-key-123456")
    assert "AIzaFAKE-test-key-123456" not in path.read_text(encoding="utf-8")


def test_L5a_tool_call_has_tool_args_ok_ms(tmp_path: Path) -> None:
    path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        responses=[tool_call("check_refund", order_id="QB-1003", sku="E-401", reason="damaged"), "Yes."]
    )
    agent = build_agent(model, Store(today="2026-12-21"), log_path=str(path))
    agent.invoke({"messages": [HumanMessage("kettle damaged")]}, {"configurable": {"thread_id": "t-5"}})
    line = next(line for line in read_log(path) if line["event"] == "tool_call")
    assert line["tool"] == "check_refund"
    assert line["args"] == {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"}
    assert line["ok"] is True
    assert isinstance(line["ms"], int) and line["ms"] >= 0


def test_L7a_summary_counts(tmp_path: Path) -> None:
    path = str(tmp_path / "copilot.jsonl")
    log_event(path, "message_in", thread_id="t", text="a", chars=1)
    log_event(path, "message_in", thread_id="t", text="b", chars=1)
    log_event(path, "message_out", thread_id="t", text="c")
    log_event(path, "tool_call", thread_id="t", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "tool_call", thread_id="t", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "tool_call", thread_id="t", tool="get_order", args={}, ok=False, ms=1)
    log_event(path, "guardrail_blocked", level="WARNING", thread_id="t", rule="jailbreak", text="x")
    log_event(path, "prompt_leak_blocked", level="WARNING", thread_id="t")
    log_event(path, "approval", thread_id="t", tool="issue_refund", decision="approve", reason="")
    log_event(path, "approval", thread_id="t", tool="issue_refund", decision="auto", reason="")
    log_event(path, "approval", thread_id="t", tool="issue_refund", decision="reject", reason="too late")
    log_event(path, "error", level="ERROR", thread_id="t", where="model", error="429")
    assert summarize_logs(path) == {
        "messages_in": 2,
        "messages_out": 1,
        "tool_calls": 3,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7b_missing_file_gives_zeros(tmp_path: Path) -> None:
    summary = summarize_logs(str(tmp_path / "nothing.jsonl"))
    assert set(summary) == {
        "messages_in", "messages_out", "tool_calls", "tool_errors",
        "blocked", "refunds_approved", "refunds_rejected", "errors",
    }
    assert all(value == 0 for value in summary.values())


def test_L8a_last_20_lines(tmp_path: Path) -> None:
    path = str(tmp_path / "copilot.jsonl")
    for number in range(30):
        log_event(path, "message_in", thread_id="abcdef123456", text=f"message {number}", chars=10)
    lines = format_last_lines(path, 20)
    assert len(lines) == 20
    assert "message 29" in lines[-1]
    assert "message 10" in lines[0]
    assert "message_in" in lines[0] and "abcdef12" in lines[0]
    assert "{" not in lines[0]  # easy to read, not raw JSON
