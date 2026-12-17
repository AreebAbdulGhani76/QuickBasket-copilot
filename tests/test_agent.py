"""Tests for Feature 2: the support chat agent (R24 to R29).

Each test is named after its acceptance criterion in specs/02-agent-logs/spec.md.
They use the fake model only: no network, no .env.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import Command

from copilot import cli
from copilot.agent import TOOL_NAMES, build_agent
from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def store() -> Store:
    return Store(today="2026-12-21")


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    return tmp_path / "copilot.jsonl"


def run(agent, text: str, thread_id: str = "t-1") -> dict:
    return agent.invoke(
        {"messages": [HumanMessage(text)]}, {"configurable": {"thread_id": thread_id}}
    )


def tool_results(result: dict) -> list[ToolMessage]:
    return [m for m in result["messages"] if isinstance(m, ToolMessage)]


def all_text(messages: list[BaseMessage]) -> str:
    return "\n".join(str(m.content) for m in messages)


def read_log(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------- R24 tools ----------

def test_R24a_exactly_five_tools(store: Store, log_path: Path) -> None:
    assert TOOL_NAMES == ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]
    model = FakeChatModel(responses=["Hello!"])
    run(build_agent(model, store, log_path=str(log_path)), "hi")
    assert sorted(model.bound_tool_names) == sorted(TOOL_NAMES)


def test_R24b_get_order_masks_phone(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1001"), "It was delivered."])
    result = run(build_agent(model, store, log_path=str(log_path)), "Where is qb1001?")
    content = tool_results(result)[0].content
    assert "QB-1001" in content
    assert "0300-*****67" in content
    assert "1234567" not in content


def test_R24c_get_order_unknown_says_not_found(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("get_order", order_id="QB-9999"), "Not found."])
    result = run(build_agent(model, store, log_path=str(log_path)), "Where is QB-9999?")
    assert "not found" in tool_results(result)[0].content.lower()


def test_R24d_find_products(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("find_products", query="milk"), "Yes."])
    result = run(build_agent(model, store, log_path=str(log_path)), "Do you sell milk?")
    content = tool_results(result)[0].content
    assert "F-102" in content
    assert "260" in content


def test_R24e_check_refund_pays_nothing(store: Store, log_path: Path) -> None:
    model = FakeChatModel(
        responses=[tool_call("check_refund", order_id="QB-1003", sku="E-401", reason="damaged"), "Eligible."]
    )
    result = run(build_agent(model, store, log_path=str(log_path)), "Kettle is damaged")
    data = json.loads(tool_results(result)[0].content)
    assert data["eligible"] is True
    assert data["amount"] == 6500
    assert store.list_refunds() == []


def test_R24f_issue_refund_pays(store: Store, log_path: Path) -> None:
    # Changed in Feature 3: G8 makes issue_refund wait for staff, so the test approves first.
    model = FakeChatModel(
        responses=[tool_call("issue_refund", order_id="QB-1003", sku="E-401", reason="damaged"), "Done."]
    )
    agent = build_agent(model, store, log_path=str(log_path))
    run(agent, "Refund the kettle")
    assert store.list_refunds() == []  # waiting for staff
    agent.invoke(Command(resume={"decisions": [{"type": "approve"}]}), {"configurable": {"thread_id": "t-1"}})
    assert store.list_refunds()[0]["refund_id"] == "RF-0001"
    assert store.list_refunds()[0]["amount"] == 6500


def test_R24g_create_ticket(store: Store, log_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            tool_call("create_ticket", summary="Rider was rude", category="complaint", priority="normal"),
            "Ticket made.",
        ]
    )
    result = run(build_agent(model, store, log_path=str(log_path)), "The rider was rude")
    assert "T-0001" in tool_results(result)[0].content
    assert store.list_tickets()[0]["summary"] == "Rider was rude"


# ---------- R25 instructions ----------

def test_R25a_instructions_have_policies_date_and_rules(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Hello!"])
    run(build_agent(model, store, log_path=str(log_path)), "hi")
    system = model.calls[0][0]
    assert isinstance(system, SystemMessage)
    text = system.content.lower()
    assert "delivery fee is rs 150" in text  # from data/policies.md
    assert "2026-12-21" in text
    for words in ["never invent", "check_refund", "roman urdu", "only", "quickbasket", "create_ticket"]:
        assert words in text


# ---------- R26 memory ----------

def test_R26a_same_thread_remembers(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Noted.", "Still on the way."])
    agent = build_agent(model, store, log_path=str(log_path))
    run(agent, "My order is QB-1017", thread_id="chat-a")
    run(agent, "any news?", thread_id="chat-a")
    assert "QB-1017" in all_text(model.calls[1])


def test_R26b_other_thread_shares_nothing(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Noted.", "Which order?"])
    agent = build_agent(model, store, log_path=str(log_path))
    run(agent, "My order is QB-1017", thread_id="chat-a")
    run(agent, "any news?", thread_id="chat-b")
    assert "QB-1017" not in all_text(model.calls[1])


# ---------- R27 terminal chat ----------

def test_R27a_tool_steps_then_reply_once(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=[tool_call("get_order", order_id="qb1005"), "QB-1005 is out for delivery."])
    agent = build_agent(model, store, log_path=str(log_path))
    shown: list[str] = []
    reply = cli.run_turn(agent, "t-1", "Where is my order qb1005?", str(log_path), out=shown.append)
    assert reply == "QB-1005 is out for delivery."
    step = next(i for i, line in enumerate(shown) if "using get_order" in line)
    answer = [i for i, line in enumerate(shown) if "QB-1005 is out for delivery." in line]
    assert len(answer) == 1
    assert step < answer[0]


def test_R27b_new_gives_new_thread(store: Store, log_path: Path) -> None:
    model = FakeChatModel(responses=["Noted.", "Which order?"])
    agent = build_agent(model, store, log_path=str(log_path))
    typed = iter(["My order is QB-1017", "new", "What was my order number?", "exit"])
    shown: list[str] = []
    cli.chat_loop(agent, str(log_path), read=lambda _prompt: next(typed), out=shown.append)
    assert len(model.calls) == 2
    assert "QB-1017" not in all_text(model.calls[1])
    threads = {line["thread_id"] for line in read_log(log_path) if line["event"] == "message_in"}
    assert len(threads) == 2


# ---------- R28 broken tool ----------

def test_R28a_broken_tool_does_not_crash(store: Store, log_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(order_id: str) -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(store, "get_order", broken)
    model = FakeChatModel(
        responses=[tool_call("get_order", order_id="QB-1001"), "Sorry, shall I make a ticket?"]
    )
    result = run(build_agent(model, store, log_path=str(log_path)), "Where is QB-1001?")
    tool_message = tool_results(result)[0]
    assert "sorry" in tool_message.content.lower()
    assert "ticket" in tool_message.content.lower()
    assert result["messages"][-1].content == "Sorry, shall I make a ticket?"
    lines = read_log(log_path)
    assert any(line["event"] == "error" and line["level"] == "ERROR" for line in lines)
    assert any(line["event"] == "tool_call" and line["ok"] is False for line in lines)


# ---------- R29 model from settings ----------

def test_R29a_no_model_or_key_in_code() -> None:
    for name in ["agent.py", "logs.py", "store.py", "safety.py", "cli.py"]:
        source = (ROOT / "copilot" / name).read_text(encoding="utf-8")
        assert "init_chat_model" not in source, name
        assert "ChatGoogleGenerativeAI" not in source, name
        assert "gemini-" not in source.lower(), name
        # A real Google key is "AIza" + 35 more characters. (logs.py may name the
        # "AIza" prefix in the pattern that hides keys: that is not a key.)
        assert not re.search(r"AIza[0-9A-Za-z_\-]{35}", source), name
