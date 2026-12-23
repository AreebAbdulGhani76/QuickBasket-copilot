"""Offline tests for Feature 7: Customer web chat (W1 to W8).

Each test is named after its acceptance criterion in specs/07-web-chat/spec.md.
Uses ScriptedChatModel, fake_embeddings(), memory_pinecone(), TicketDesk(":memory:"),
and FastAPI TestClient — never calls Gemini or Pinecone Cloud.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.customer_agent import load_customers
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import ScriptedChatModel, fake_embeddings, memory_pinecone, tool_call

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
HELP_DIR = DATA_DIR / "help"
WEB_DIR = ROOT_DIR / "web"
TODAY = "2026-12-21"


def _make_search() -> HelpSearch:
    emb = fake_embeddings()
    client = memory_pinecone()
    build_index(client, emb, collection="quickbasket-help", folder=str(HELP_DIR))
    return HelpSearch(client, emb, collection="quickbasket-help", min_score=0.6)


def _make_client(
    tmp_path: Path,
    responses: list[Any] | None = None,
    structured_responses: list[Any] | None = None,
) -> tuple[TestClient, ScriptedChatModel, TicketDesk]:
    model = ScriptedChatModel(
        responses=responses or [],
        structured_responses=structured_responses or [],
    )
    store = Store(data_dir=str(DATA_DIR), today=TODAY)
    desk = TicketDesk(":memory:")
    customers = load_customers(str(DATA_DIR / "customers.json"))
    app = create_app(
        model=model,
        store=store,
        desk=desk,
        search=_make_search(),
        customers=customers,
        log_path=str(tmp_path / "web_chat.jsonl"),
    )
    return TestClient(app), model, desk


def _login(client: TestClient, customer_id: str, last4: str) -> dict[str, Any]:
    res = client.post("/api/login", json={"customer_id": customer_id, "last4": last4})
    assert res.status_code == 200
    return res.json()


def test_W1a_serves_login_ui_and_returns_clear_error_or_session(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path)

    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers.get("content-type", "")
    html = page.text
    assert 'id="login-form"' in html
    assert 'id="customer-id"' in html
    assert 'id="last4"' in html
    assert 'id="login-error"' in html
    assert "Sign in" in html

    css = client.get("/web/styles.css")
    assert css.status_code == 200
    js = client.get("/web/app.js")
    assert js.status_code == 200
    assert "/api/login" in js.text

    bad = client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
    assert bad.status_code == 401
    assert bad.json() == {"detail": "Wrong customer ID or digits."}

    good = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    assert good.status_code == 200
    assert good.json()["customer_id"] == "C-101"
    assert good.json()["name"] == "Ayesha Siddiqui"
    assert isinstance(good.json()["token"], str) and good.json()["token"]


def test_W2a_web_chat_has_composer_send_button_and_typing_indicator_hooks(tmp_path: Path) -> None:
    client, _, _ = _make_client(tmp_path, responses=["Debit and credit cards are accepted."])
    html = client.get("/").text
    js = client.get("/web/app.js").text

    assert 'id="chat-view"' in html
    assert 'id="chat-messages"' in html
    assert 'id="message-input"' in html
    assert 'id="send-btn"' in html
    assert 'id="typing-indicator"' in html
    assert "typing…" in html

    assert "setTyping(true)" in js
    assert "setTyping(false)" in js
    assert "sendBtn.disabled" in js
    assert "/api/chat" in js

    login = _login(client, "C-101", "4567")
    res = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "chat-1", "message": "Can I pay with card?"},
    )
    assert res.status_code == 200
    assert res.json()["reply"] == "Debit and credit cards are accepted."


def test_W3a_chat_renders_sources_per_answer_without_stale_leak(tmp_path: Path) -> None:
    card_chunk = (
        "Our riders carry a card machine. Debit and credit cards are accepted at your door."
    )
    client, _, _ = _make_client(
        tmp_path,
        responses=[
            tool_call("search_help", query=card_chunk),
            "Debit and credit cards are accepted at your door. (From: Payment methods)",
            "Your order QB-1001 was delivered.",
        ],
    )
    js = client.get("/web/app.js").text
    assert "message-sources" in js
    assert "data.sources" in js or "msg.sources" in js

    login = _login(client, "C-101", "4567")
    headers = {"Authorization": f"Bearer {login['token']}"}

    turn1 = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Can I pay with card?"},
    )
    assert turn1.status_code == 200
    assert turn1.json()["sources"] == ["Payment methods › Card on delivery"]

    turn2 = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-1", "message": "Thanks!"},
    )
    assert turn2.status_code == 200
    assert turn2.json()["sources"] == []


def test_W4a_chat_renders_ticket_number_and_status_when_created(tmp_path: Path) -> None:
    client, _, _ = _make_client(
        tmp_path,
        responses=[
            tool_call("request_refund", order_id="QB-1003", sku="E-401", reason="not_working"),
            "I have created a refund review ticket for your kettle.",
        ],
    )
    js = client.get("/web/app.js").text
    assert "ticket-badge" in js
    assert "ticket_id" in js
    assert "ticket.status" in js

    login = _login(client, "C-103", "6789")
    res = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "chat-1", "message": "My kettle in QB-1003 is not working"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert "T-0001" in body["reply"]
    assert "Our team replies within 24 hours." in body["reply"]


def test_W5a_my_tickets_view_shows_own_tickets_and_staff_replies_only(tmp_path: Path) -> None:
    client, _, desk = _make_client(tmp_path)
    html = client.get("/").text
    js = client.get("/web/app.js").text

    assert 'id="my-tickets-btn"' in html
    assert "My tickets" in html
    assert 'id="tickets-view"' in html
    assert 'id="tickets-list"' in html
    assert "/api/tickets" in js
    assert "staff_reply" in js
    assert "internal_note" not in js

    created = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Refund review for QB-1003 kettle",
        order_id="QB-1003",
        refund={"sku": "E-401", "amount": 6500, "refund_reason": "not_working"},
    )
    desk.add_note(created["ticket_id"], "Internal: verify serial number")
    desk.reply(created["ticket_id"], "Your replacement kettle is dispatched")
    desk.create(customer_id="C-101", reason="asked_for_human", summary="Ayesha needs help")

    login = _login(client, "C-103", "6789")
    res = client.get("/api/tickets", headers={"Authorization": f"Bearer {login['token']}"})
    assert res.status_code == 200
    tickets = res.json()["tickets"]
    assert len(tickets) == 1
    assert tickets[0] == {
        "ticket_id": created["ticket_id"],
        "status": "waiting_on_customer",
        "summary": "Refund review for QB-1003 kettle",
        "order_id": "QB-1003",
        "staff_reply": "Your replacement kettle is dispatched",
    }


def test_W6a_talk_to_person_button_triggers_asked_for_human_handover(tmp_path: Path) -> None:
    client, _, desk = _make_client(
        tmp_path,
        responses=["I have handed this over to our support team."],
    )
    html = client.get("/").text
    js = client.get("/web/app.js").text

    assert 'id="talk-human-btn"' in html
    assert "Talk to a person" in html
    assert "Talk to a person" in js

    login = _login(client, "C-101", "4567")
    res = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "chat-1", "message": "Talk to a person"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ticket"] == {"ticket_id": "T-0001", "status": "open"}
    assert "T-0001" in body["reply"]
    assert "Our team replies within 24 hours." in body["reply"]
    saved = desk.get("T-0001")
    assert saved is not None and saved["reason"] == "asked_for_human"


def test_W7a_new_chat_and_logout_controls_and_backend_session_reset(tmp_path: Path) -> None:
    client, model, _ = _make_client(
        tmp_path,
        responses=["Turn one in chat A.", "Fresh reply in chat B."],
    )
    html = client.get("/").text
    js = client.get("/web/app.js").text

    assert 'id="new-chat-btn"' in html
    assert "New chat" in html
    assert 'id="logout-btn"' in html
    assert "Log out" in html
    assert "/api/logout" in js

    login = _login(client, "C-101", "4567")
    headers = {"Authorization": f"Bearer {login['token']}"}

    r1 = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-a", "message": "First message in A"},
    )
    assert r1.status_code == 200

    r2 = client.post(
        "/api/chat",
        headers=headers,
        json={"chat_id": "chat-b", "message": "Second message in B"},
    )
    assert r2.status_code == 200
    assert not any("First message in A" in str(m.content) for m in model.calls[1])

    logout = client.post("/api/logout", headers=headers)
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}
    assert client.get("/api/tickets", headers=headers).status_code == 401


def test_W8a_web_files_have_no_secrets_call_only_backend_and_support_phone_viewport() -> None:
    assert WEB_DIR.is_dir()
    files = [p for p in WEB_DIR.rglob("*") if p.is_file()]
    assert {p.name for p in files} >= {"index.html", "styles.css", "app.js"}

    secret_patterns = [
        r"GOOGLE_API_KEY",
        r"PINECONE_API_KEY",
        r"AIza[0-9A-Za-z_-]{10,}",
        r"pcsk_[0-9A-Za-z_-]{10,}",
        r"sk-[0-9A-Za-z_-]{10,}",
    ]
    for path in files:
        content = path.read_text(encoding="utf-8")
        for pat in secret_patterns:
            assert not re.search(pat, content), f"Secret-like pattern {pat} found in {path}"
        assert "http://" not in content and "https://" not in content, (
            f"External URL found in {path}; web/ must call only relative backend /api routes"
        )

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    assert 'name="viewport"' in html and "width=device-width" in html
    assert "@media" in css and ("max-width: 600px" in css or "max-width: 480px" in css)
    assert "overflow-x: hidden" in css
    assert ".innerHTML" not in js
