"""Offline tests for Feature 6: Tickets, handover, triage, and staff desk (T1 to T13, X2 to X4).

Each test is named after its acceptance criterion in specs/06-tickets/spec.md.
Uses ScriptedChatModel, TicketDesk(':memory:') / tmp_path SQLite, and FastAPI TestClient.
Never calls Gemini or Pinecone Cloud.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from copilot.agent import build_agent
from copilot.api import create_app
from copilot.cli import main as cli_main
from copilot.customer_agent import (
    CUSTOMER_TOOL_NAMES,
    build_customer_agent,
    chat_once,
    load_customers,
)
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import (
    MOVES,
    REASONS,
    STATUSES,
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)
from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import ScriptedChatModel, fake_embeddings, memory_pinecone, tool_call

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HELP_DIR = DATA_DIR / "help"
TODAY = "2026-12-21"


def _make_search() -> HelpSearch:
    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    return HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)


def _make_triage(
    category: str = "other",
    priority: str = "normal",
    language: str = "english",
    order_id: str | None = None,
    summary: str = "Customer needs help",
    needs_human: bool = True,
) -> TicketTriage:
    return TicketTriage(
        category=category,
        priority=priority,
        language=language,
        order_id=order_id,
        summary=summary,
        needs_human=needs_human,
    )


def _make_app_client(
    tmp_path: Path,
    responses: list[Any] | None = None,
    structured_responses: list[Any] | None = None,
    db_file: Path | None = None,
    data_dir: Path | None = None,
) -> tuple[TestClient, ScriptedChatModel, Store, TicketDesk, Path]:
    model = ScriptedChatModel(
        responses=responses or [],
        structured_responses=structured_responses or [],
    )
    store = Store(
        data_dir=str(data_dir or DATA_DIR),
        today=TODAY,
        db_path=str(db_file) if db_file else None,
    )
    desk = TicketDesk(str(db_file) if db_file else ":memory:")
    customers = load_customers(str((data_dir or DATA_DIR) / "customers.json"))
    log_path = tmp_path / "tickets.jsonl"
    app = create_app(
        model=model,
        store=store,
        desk=desk,
        search=_make_search(),
        customers=customers,
        log_path=str(log_path),
    )
    return TestClient(app), model, store, desk, log_path


def _login_headers(client: TestClient, customer_id: str, last4: str) -> dict[str, str]:
    res = client.post("/api/login", json={"customer_id": customer_id, "last4": last4})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_X2a_small_refund_paid_immediately_while_staff_G8_unchanged(tmp_path: Path) -> None:
    client, _, store, desk, _ = _make_app_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1001", sku="F-102", reason="damaged"),
            "Your Rs 520 refund for milk has been paid (RF-0001).",
        ],
    )
    headers = _login_headers(client, "C-101", "4567")
    res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "c1", "message": "The milk in QB-1001 was spoiled, refund please"},
    )
    assert res.status_code == 200
    assert res.json()["ticket"] is None
    assert len(store.list_refunds()) == 1
    assert store.list_refunds()[0]["refund_id"] == "RF-0001"
    assert store.list_refunds()[0]["amount"] == 520
    assert desk.for_customer("C-101") == []

    # Staff copilot still pauses on issue_refund for G8.
    staff_store = Store(data_dir=str(DATA_DIR), today=TODAY)
    staff_model = ScriptedChatModel(
        responses=[tool_call("issue_refund", order_id="QB-1001", sku="F-102", reason="damaged")]
    )
    staff_agent = build_agent(staff_model, staff_store, log_path=str(tmp_path / "staff.jsonl"))
    out = staff_agent.invoke(
        {"messages": [{"role": "user", "content": "Refund milk in QB-1001"}]},
        config={"configurable": {"thread_id": "staff-1"}},
    )
    assert "__interrupt__" in out


def test_X3a_store_and_desk_persist_refunds_and_tickets_across_restarts(tmp_path: Path) -> None:
    db_file = tmp_path / "quickbasket.db"

    store1 = Store(data_dir=str(DATA_DIR), today=TODAY, db_path=str(db_file))
    desk1 = TicketDesk(str(db_file))
    paid = store1.issue_refund("QB-1001", "F-102", "damaged")
    assert paid == {"ok": True, "refund_id": "RF-0001", "amount": 520}
    t = desk1.create("C-103", "refund_review", "Kettle refund", order_id="QB-1003")
    assert t["ticket_id"] == "T-0001"

    # Simulate program restart by creating fresh Store & TicketDesk on same file.
    store2 = Store(data_dir=str(DATA_DIR), today=TODAY, db_path=str(db_file))
    desk2 = TicketDesk(str(db_file))
    assert len(store2.list_refunds()) == 1
    assert store2.list_refunds()[0]["refund_id"] == "RF-0001"
    again = store2.issue_refund("QB-1001", "F-102", "damaged")
    assert again["ok"] is False
    assert "already been refunded" in again["error"]
    assert desk2.get("T-0001") is not None
    assert desk2.get("T-0001")["customer_id"] == "C-103"


def test_X4a_new_ticket_triaged_and_falls_back_cleanly_on_error(tmp_path: Path) -> None:
    # 1) Successful triage enriches category, order_id, language, needs_human, and priority.
    triage_obj = _make_triage(
        category="delivery_problem",
        priority="high",
        language="roman_urdu",
        order_id="QB-1005",
        summary="Order QB-1005 late",
        needs_human=True,
    )
    client, _, _, desk, _ = _make_app_client(
        tmp_path,
        responses=["I am escalating this to our team."],
        structured_responses=[triage_obj],
    )
    headers = _login_headers(client, "C-105", "9011")
    res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "c1", "message": "Mera order QB-1005 late hai, talk to someone"},
    )
    assert res.status_code == 200
    saved = desk.get("T-0001")
    assert saved is not None
    assert saved["category"] == "delivery_problem"
    assert saved["priority"] == "high"
    assert saved["order_id"] == "QB-1005"
    assert saved["language"] == "roman_urdu"
    assert bool(saved["needs_human"]) is True

    # 2) Failing triage (structured_responses empty -> IndexError) still creates ticket with defaults.
    client2, _, _, desk2, _ = _make_app_client(
        tmp_path / "fallback",
        responses=["Connecting you to a person."],
        structured_responses=[],
    )
    headers2 = _login_headers(client2, "C-105", "9011")
    res2 = client2.post(
        "/api/chat",
        headers=headers2,
        json={"chat_id": "c1", "message": "Please let me talk to a real person"},
    )
    assert res2.status_code == 200
    assert res2.json()["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert desk2.get("T-0001")["priority"] == "normal"


def test_T1a_ticket_desk_persists_tickets_in_sqlite_file(tmp_path: Path) -> None:
    db_file = tmp_path / "desk.db"
    desk1 = TicketDesk(str(db_file))
    created = desk1.create("C-103", "asked_for_human", "Need assistance", order_id="QB-1003")
    assert created["ok"] is True

    desk2 = TicketDesk(str(db_file))
    loaded = desk2.get(created["ticket_id"])
    assert loaded is not None
    assert loaded["customer_id"] == "C-103"
    assert loaded["order_id"] == "QB-1003"


def test_T2a_ticket_stores_all_fields_masks_pii_and_truncates_summary() -> None:
    desk = TicketDesk(":memory:")
    long_summary = "Call 0346-1456789 " + ("x" * 250)
    res = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary=long_summary,
        category="refund",
        order_id="QB-1003",
        chat_summary="My phone is 0346-1456789 and email sana@example.com " + ("y" * 520),
        refund={"sku": "E-401", "amount": 6500},
        language="english",
        needs_human=True,
    )
    assert res["ok"] is True
    ticket = desk.get("T-0001")
    assert ticket is not None
    expected_keys = {
        "ticket_id",
        "customer_id",
        "order_id",
        "category",
        "priority",
        "status",
        "reason",
        "summary",
        "chat_summary",
        "language",
        "needs_human",
        "created_at",
        "updated_at",
        "staff_reply",
        "internal_note",
        "refund_sku",
        "refund_amount",
    }
    assert expected_keys.issubset(ticket.keys())
    assert "0346-1456789" not in ticket["summary"]
    assert "[PHONE]" in ticket["summary"]
    assert len(ticket["summary"]) <= 200
    assert "sana@example.com" not in ticket["chat_summary"]
    assert "[EMAIL]" in ticket["chat_summary"]
    assert len(ticket["chat_summary"]) <= 500
    assert ticket["refund_sku"] == "E-401"
    assert ticket["refund_amount"] == 6500


def test_T3a_status_transitions_allow_valid_and_refuse_invalid_moves() -> None:
    assert STATUSES == ("open", "in_progress", "waiting_on_customer", "resolved", "closed")
    assert MOVES["closed"] == ()

    desk = TicketDesk(":memory:")
    desk.create("C-101", "not_found", "Question about Lahore branch")

    assert desk.set_status("T-0001", "closed")["ok"] is False  # open -> closed disallowed
    assert desk.set_status("T-0001", "in_progress") == {"ok": True}
    assert desk.set_status("T-0001", "resolved") == {"ok": True}
    assert desk.set_status("T-0001", "closed") == {"ok": True}
    assert desk.set_status("T-0001", "open")["ok"] is False  # closed is final


def test_T4a_detect_handover_checks_safety_legal_then_human() -> None:
    assert REASONS["safety"] == "urgent"
    assert REASONS["legal"] == "high"
    assert REASONS["asked_for_human"] == "normal"

    assert detect_handover("The kettle from QB-1003 gave a shock and smoke!") == "safety"
    assert detect_handover("I will call my lawyer and post on facebook") == "legal"
    # Safety wins over legal/human when multiple match.
    assert detect_handover("My lawyer says the kettle caused fire, get a manager") == "safety"
    assert detect_handover("Please let me speak to a manager") == "asked_for_human"
    assert detect_handover("Where is my order QB-1005?") is None


def test_T5a_human_phrases_match_case_and_extra_spaces() -> None:
    assert detect_handover("Can I talk to someone?") == "asked_for_human"
    assert detect_handover("KISI   SE   BAAT karni hai") == "asked_for_human"
    assert detect_handover("Banday se baat karwao") == "asked_for_human"
    assert detect_handover("AGENT   se   baat") == "asked_for_human"


def test_T6a_triage_keeps_higher_priority_and_applies_R20_to_R23() -> None:
    model = ScriptedChatModel(
        structured_responses=[
            _make_triage(
                category="complaint",
                priority="low",
                language="mixed",
                order_id=None,
                summary="s" * 160,
                needs_human=False,
            )
        ]
    )
    triaged = triage_message("There was a spark in order qb1003!", model)
    assert triaged.order_id == "QB-1003"
    assert triaged.priority == "urgent"
    assert triaged.needs_human is True
    assert len(triaged.summary) <= 120

    desk = TicketDesk(":memory:")
    created = desk.create(
        customer_id="C-103",
        reason="refund_review",  # REASONS['refund_review'] == 'high'
        summary="Kettle refund",
        priority="low",  # lower than reason default
    )
    assert created["ok"] is True
    assert desk.get("T-0001")["priority"] == "high"

    # apply_priority_rules handles legal phrases too.
    legal = apply_priority_rules(_make_triage(priority="normal", needs_human=False), "I will go to court")
    assert legal.priority == "high"
    assert legal.needs_human is True


def test_T7a_duplicate_open_issue_appends_note_and_reuses_ticket_id() -> None:
    desk = TicketDesk(":memory:")
    first = desk.create("C-103", "asked_for_human", "I want to talk to a real person")
    second = desk.create("C-103", "asked_for_human", "Still waiting for a real person")

    assert first == {"ok": True, "ticket_id": "T-0001", "status": "open", "existing": False}
    assert second == {"ok": True, "ticket_id": "T-0001", "status": "open", "existing": True}
    assert "Still waiting for a real person" in desk.get("T-0001")["internal_note"]

    # Same order_id also reuses the open ticket.
    o1 = desk.create("C-103", "refund_review", "Refund kettle", order_id="QB-1003")
    o2 = desk.create("C-103", "not_found", "Another note on QB-1003", order_id="QB-1003")
    assert o1["ticket_id"] == o2["ticket_id"] == "T-0002"
    assert o2["existing"] is True


def _copy_data_with_boundary_orders(tmp_path: Path) -> Path:
    data_copy = tmp_path / "data"
    shutil.copytree(DATA_DIR, data_copy)
    products = json.loads((data_copy / "products.json").read_text(encoding="utf-8"))
    products.extend(
        [
            {"sku": "G-901", "name": "Test 500 item", "category": "grocery", "price": 500, "in_stock": True},
            {"sku": "G-902", "name": "Test 1001 item", "category": "grocery", "price": 1001, "in_stock": True},
        ]
    )
    (data_copy / "products.json").write_text(json.dumps(products), encoding="utf-8")

    orders = json.loads((data_copy / "orders.json").read_text(encoding="utf-8"))
    orders.append(
        {
            "order_id": "QB-1099",
            "customer_name": "Ayesha Siddiqui",
            "phone": "0300-1234567",
            "area": "Gulshan-e-Iqbal",
            "note": "",
            "status": "delivered",
            "placed_on": "2026-12-19",
            "delivered_on": "2026-12-20",
            "items": [
                {"sku": "G-901", "qty": 2, "price": 500},
                {"sku": "G-902", "qty": 1, "price": 1001},
            ],
            "delivery_fee": 0,
            "total": 2001,
        }
    )
    (data_copy / "orders.json").write_text(json.dumps(orders), encoding="utf-8")

    customers = json.loads((data_copy / "customers.json").read_text(encoding="utf-8"))
    customers[0]["order_ids"].append("QB-1099")
    (data_copy / "customers.json").write_text(json.dumps(customers), encoding="utf-8")
    return data_copy


def test_T8a_refund_at_1000_is_paid_immediately(tmp_path: Path) -> None:
    data_copy = _copy_data_with_boundary_orders(tmp_path)
    client, _, store, desk, _ = _make_app_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1099", sku="G-901", reason="damaged"),
            "Paid Rs 1,000 refund (RF-0001).",
        ],
        data_dir=data_copy,
    )
    headers = _login_headers(client, "C-101", "4567")
    res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "c1", "message": "Refund G-901 in QB-1099"},
    )
    assert res.status_code == 200
    assert res.json()["ticket"] is None
    assert store.list_refunds()[0]["amount"] == 1000
    assert desk.for_customer("C-101") == []


def test_T8b_refund_over_1000_creates_high_refund_review_ticket(tmp_path: Path) -> None:
    # 1) Exact boundary at Rs 1,001
    data_copy = _copy_data_with_boundary_orders(tmp_path)
    client_1001, _, store_1001, desk_1001, _ = _make_app_client(
        tmp_path / "b1001",
        responses=[
            tool_call("request_refund", order_id="QB-1099", sku="G-902", reason="damaged"),
            "Refund review ticket created.",
        ],
        structured_responses=[_make_triage(category="refund", order_id="QB-1099")],
        data_dir=data_copy,
    )
    h1 = _login_headers(client_1001, "C-101", "4567")
    r1 = client_1001.post("/api/chat", headers=h1, json={"chat_id": "c1", "message": "Refund G-902"})
    assert r1.status_code == 200
    assert store_1001.list_refunds() == []
    assert r1.json()["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert desk_1001.get("T-0001")["priority"] == "high"
    assert desk_1001.get("T-0001")["refund_amount"] == 1001

    # 2) Real store order QB-1003 kettle Rs 6,500
    client_kettle, _, store_kettle, desk_kettle, _ = _make_app_client(
        tmp_path / "kettle",
        responses=[
            tool_call("request_refund", order_id="QB-1003", sku="E-401", reason="not_working"),
            "Refund ticket created for kettle.",
        ],
        structured_responses=[_make_triage(category="refund", order_id="QB-1003")],
    )
    h2 = _login_headers(client_kettle, "C-103", "6789")
    r2 = client_kettle.post(
        "/api/chat",
        headers=h2,
        json={"chat_id": "c1", "message": "My kettle in QB-1003 is not working"},
    )
    assert r2.status_code == 200
    assert store_kettle.list_refunds() == []
    assert desk_kettle.get("T-0001")["reason"] == "refund_review"
    assert desk_kettle.get("T-0001")["refund_amount"] == 6500


def test_T8c_ineligible_refund_is_refused_without_ticket_or_refund(tmp_path: Path) -> None:
    client, _, store, desk, _ = _make_app_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1005", sku="G-202", reason="damaged"),
            "Order QB-1005 is out for delivery, so it cannot be refunded yet.",
        ],
    )
    headers = _login_headers(client, "C-105", "9011")
    res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "c1", "message": "Refund QB-1005"},
    )
    assert res.status_code == 200
    assert res.json()["ticket"] is None
    assert store.list_refunds() == []
    assert desk.for_customer("C-105") == []


def test_T9a_ticket_reply_includes_id_status_and_24h_message(tmp_path: Path) -> None:
    client, _, _, _, _ = _make_app_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1003", sku="E-401", reason="not_working"),
            "I submitted your refund request.",
        ],
        structured_responses=[_make_triage(category="refund", order_id="QB-1003")],
    )
    headers = _login_headers(client, "C-103", "6789")
    res = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "c1", "message": "My kettle in QB-1003 is not working"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert "T-0001" in body["reply"]
    assert "open" in body["reply"]
    assert "Our team replies within 24 hours." in body["reply"]


def test_T10a_for_customer_hides_internal_notes_and_other_customers() -> None:
    desk = TicketDesk(":memory:")
    desk.create("C-103", "asked_for_human", "Kettle issue", order_id="QB-1003")
    desk.add_note("T-0001", "Internal: customer was upset")
    desk.reply("T-0001", "We are checking with our supplier.")
    desk.create("C-101", "not_found", "Lahore store?")

    c103 = desk.for_customer("C-103")
    assert len(c103) == 1
    assert set(c103[0].keys()) == {"ticket_id", "status", "summary", "order_id", "staff_reply"}
    assert c103[0]["ticket_id"] == "T-0001"
    assert c103[0]["status"] == "waiting_on_customer"
    assert c103[0]["staff_reply"] == "We are checking with our supplier."


def test_T11a_staff_desk_orders_urgent_first_replies_approves_and_rejects(
    tmp_path: Path, monkeypatch: Any, capsys: Any
) -> None:
    db_file = tmp_path / "staff.db"
    desk = TicketDesk(str(db_file))
    store = Store(data_dir=str(DATA_DIR), today=TODAY, db_path=str(db_file))

    desk.create("C-101", "not_found", "Normal older ticket")  # T-0001 normal
    desk.create("C-103", "safety", "Kettle smoke!")  # T-0002 urgent
    desk.create(
        "C-103",
        "refund_review",
        "Kettle refund",
        category="refund",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )  # T-0003 high

    ordered = [t["ticket_id"] for t in desk.open_tickets()]
    assert ordered == ["T-0002", "T-0003", "T-0001"]

    # Staff reply sets waiting_on_customer.
    replied = desk.reply("T-0001", "Sorry, we only deliver in Karachi.")
    assert replied["ok"] is True
    assert desk.get("T-0001")["status"] == "waiting_on_customer"

    # Approve refund ticket pays and resolves; second approval refuses.
    approved = approve_refund_ticket(desk, store, "T-0003")
    assert approved == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    assert desk.get("T-0003")["status"] == "resolved"
    assert approve_refund_ticket(desk, store, "T-0003")["ok"] is False

    # Reject a refund ticket sets staff reply and resolves without paying.
    desk.create(
        "C-101",
        "refund_review",
        "Another refund",
        category="refund",
        order_id="QB-1001",
        refund={"sku": "F-102", "amount": 520, "refund_reason": "damaged"},
    )  # T-0004
    rejected = reject_refund_ticket(desk, "T-0004", "Photo proof missing")
    assert rejected["ok"] is True
    assert desk.get("T-0004")["status"] == "resolved"
    assert "Photo proof missing" in desk.get("T-0004")["staff_reply"]
    assert len(store.list_refunds()) == 1  # only RF-0001 paid

    # CLI staff commands work against DB_PATH.
    monkeypatch.setenv("DB_PATH", str(db_file))
    monkeypatch.setenv("STORE_TODAY", TODAY)
    cli_main(["staff", "tickets"])
    captured = capsys.readouterr().out
    assert "T-0002" in captured
    assert "T-0001" in captured


def test_T12a_logs_all_five_ticket_and_refund_events_with_customer_id(tmp_path: Path) -> None:
    db_file = tmp_path / "logs_test.db"
    client, _, store, desk, log_path = _make_app_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1001", sku="F-102", reason="damaged"),
            "Small refund paid.",
            tool_call("request_refund", order_id="QB-1003", sku="E-401", reason="not_working"),
            "Refund ticket created.",
            "Escalated to staff.",
        ],
        structured_responses=[
            _make_triage(category="refund", order_id="QB-1003"),
            _make_triage(category="complaint", priority="normal"),
        ],
        db_file=db_file,
    )
    h1 = _login_headers(client, "C-101", "4567")
    h2 = _login_headers(client, "C-103", "6789")

    client.post("/api/chat", headers=h1, json={"chat_id": "c1", "message": "Refund milk"})
    client.post("/api/chat", headers=h2, json={"chat_id": "c1", "message": "Refund kettle"})
    client.post("/api/chat", headers=h2, json={"chat_id": "c2", "message": "Talk to a real person"})
    approve_refund_ticket(desk, store, "T-0001", log_path=str(log_path))

    entries = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    events = {entry["event"] for entry in entries}
    for required in ("refund_paid", "refund_ticket", "ticket_created", "ticket_updated", "escalated"):
        assert required in events
    for entry in entries:
        assert "customer_id" in entry


def test_T13a_customer_has_no_approve_or_status_change_tool_or_endpoint(tmp_path: Path) -> None:
    assert "issue_refund" not in CUSTOMER_TOOL_NAMES
    assert "approve_refund" not in CUSTOMER_TOOL_NAMES
    assert "set_status" not in CUSTOMER_TOOL_NAMES

    client, _, _, _, _ = _make_app_client(tmp_path)
    route_paths = {route.path for route in client.app.routes}
    assert not any("approve" in path or "status" in path for path in route_paths)
