"""FastAPI backend for the QuickBasket Support Copilot web console (Feature 4).

Reuses `build_agent`, `Store`, and the turn/approval helpers from `copilot.cli`.
No global variables hold data: store, agent, log_path, and per-chat metadata
live in `app.state` via `create_app(model, store, log_path)`.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command
from pydantic import BaseModel

from copilot.agent import build_agent
from copilot.cli import (
    SORRY_REPLY,
    _config,
    _final_reply,
    _pending_actions,
    new_thread_id,
)
from copilot.guardrails import FLAG_SUMMARY
from copilot.logs import DEFAULT_LOG_PATH, _clean, _read_lines, log_event, summarize_logs
from copilot.store import Store

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class MessageRequest(BaseModel):
    """Customer message sent from the staff console."""

    message: str


class ApprovalRequest(BaseModel):
    """Staff approval or rejection for a pending refund."""

    decision: Literal["approve", "reject"]
    reason: str = ""


def _guardrail_status(
    agent: Any, store: Store, chat: dict[str, Any], thread_id: str
) -> dict[str, Any]:
    """Read per-chat guardrail strike count and flag ticket from agent state."""
    values = agent.get_state(_config(thread_id)).values or {}
    blocked_count = int(values.get("blocked_count", 0))
    flagged = bool(values.get("flagged", False))
    ticket_id = chat.get("flag_ticket_id")
    if flagged and not ticket_id:
        for ticket in reversed(store.list_tickets()):
            if ticket.get("summary") == FLAG_SUMMARY:
                ticket_id = ticket.get("ticket_id")
                chat["flag_ticket_id"] = ticket_id
                break
    status = "flagged" if flagged else ("warning" if blocked_count > 0 else "normal")
    return {
        "status": status,
        "blocked_count": blocked_count,
        "flagged": flagged,
        "ticket_id": ticket_id,
    }


def _collect_chunk(
    chunk: dict[str, Any],
    store: Store,
    chat: dict[str, Any],
    tool_steps: list[dict[str, str]],
) -> None:
    """Record newly seen tool calls and update order/ticket context cards."""
    shown: set[str] = chat["shown_calls"]
    for update in chunk.values():
        if not isinstance(update, dict):
            continue
        for msg in update.get("messages", []) or []:
            if isinstance(msg, AIMessage):
                for call in msg.tool_calls:
                    call_id = call.get("id", "")
                    if call_id in shown:
                        continue
                    shown.add(call_id)
                    tool_steps.append(
                        {"id": call_id, "name": str(call.get("name", "")), "status": "done"}
                    )
            elif isinstance(msg, ToolMessage):
                _update_context_from_tool(msg, store, chat)


def _update_context_from_tool(msg: ToolMessage, store: Store, chat: dict[str, Any]) -> None:
    """Extract masked order or ticket info from a tool result for the right-hand card."""
    try:
        parsed = json.loads(msg.content) if isinstance(msg.content, str) else msg.content
    except (json.JSONDecodeError, TypeError):
        return
    if not isinstance(parsed, dict):
        return
    if msg.name == "get_order" and parsed.get("order_id"):
        chat["context"]["order"] = _clean(parsed)
    elif msg.name == "create_ticket" and parsed.get("ok") and parsed.get("ticket_id"):
        tid = parsed["ticket_id"]
        ticket = next((t for t in store.list_tickets() if t.get("ticket_id") == tid), parsed)
        chat["context"]["ticket"] = _clean(ticket)


def _pending_payload(pending: list[Any], store: Store, tool_steps: list[dict[str, str]]) -> dict[str, Any]:
    """Build the pending refund approval payload and mark the waiting tool step."""
    for step in reversed(tool_steps):
        if step["name"] == "issue_refund":
            step["status"] = "waiting"
            break
    actions = pending[0].value.get("action_requests", [])
    action = actions[0] if actions else {}
    args = action.get("args", {})
    order_id = str(args.get("order_id", ""))
    sku = str(args.get("sku", ""))
    reason = str(args.get("reason", ""))
    check = store.check_refund(order_id, sku, reason)
    return {
        "order_id": order_id,
        "sku": sku,
        "reason": reason,
        "amount": check["amount"],
        "eligible": check["eligible"],
        "message": _clean(check["message"]),
    }


def _resume_decisions(
    interrupt: Any, decision: str, reason: str, thread_id: str, log_path: str
) -> dict[str, Any]:
    """Log the staff decision (L6) and build the LangGraph resume payload."""
    decisions = []
    for action in interrupt.value.get("action_requests", []):
        log_event(
            log_path,
            "approval",
            thread_id=thread_id,
            tool=action.get("name"),
            decision=decision,
            reason=reason,
        )
        if decision == "approve":
            decisions.append({"type": "approve"})
        else:
            decisions.append({"type": "reject", "message": reason})
    return {"decisions": decisions}


def _run_stream(
    app: FastAPI,
    chat_id: str,
    payload: Any,
    tool_steps: list[dict[str, str]],
) -> dict[str, Any]:
    """Stream an agent turn or resume until completion, approval pause, or error."""
    agent = app.state.agent
    store: Store = app.state.store
    log_path: str = app.state.log_path
    chat = app.state.chats[chat_id]
    try:
        for chunk in agent.stream(payload, _config(chat_id), stream_mode="updates"):
            _collect_chunk(chunk, store, chat, tool_steps)
        pending = _pending_actions(agent, chat_id)
        guardrail = _guardrail_status(agent, store, chat, chat_id)
        if pending:
            return {
                "status": "approval_required",
                "thread_id": chat_id,
                "tool_steps": tool_steps,
                "pending_approval": _pending_payload(pending, store, tool_steps),
                "guardrail": guardrail,
                "context": chat["context"],
            }
        reply = _clean(_final_reply(agent, chat_id))
        return {
            "status": "completed",
            "thread_id": chat_id,
            "reply": reply,
            "tool_steps": tool_steps,
            "guardrail": guardrail,
            "context": chat["context"],
        }
    except Exception as error:
        log_event(
            log_path,
            "error",
            level="ERROR",
            thread_id=chat_id,
            where="chat",
            error=f"{type(error).__name__}: {error}",
        )
        guardrail = _guardrail_status(agent, store, chat, chat_id)
        is_rate_limit = "429" in str(error) or "rate" in str(error).lower()
        reply = (
            "Sorry, our AI service is busy right now (rate limit). Please wait a moment and try again."
            if is_rate_limit
            else SORRY_REPLY
        )
        return {
            "status": "error",
            "thread_id": chat_id,
            "reply": reply,
            "tool_steps": tool_steps,
            "guardrail": guardrail,
            "context": chat["context"],
        }


def create_app(
    model: Any = None,
    store: Store | None = None,
    log_path: str = DEFAULT_LOG_PATH,
) -> FastAPI:
    """Create the FastAPI app with isolated store, agent, log_path, and chats in app.state."""
    if store is None:
        store = Store()
    if model is None:
        from copilot.config import get_model

        model = get_model()

    app = FastAPI(title="QuickBasket Support Copilot")
    app.state.store = store
    app.state.agent = build_agent(model, store, log_path=log_path)
    app.state.log_path = log_path
    app.state.chats = {}

    @app.post("/api/chats", status_code=201)
    def create_chat() -> dict[str, Any]:
        """Create a new isolated chat session and return its thread_id."""
        thread_id = new_thread_id()
        created_at = datetime.now().isoformat(timespec="seconds")
        app.state.chats[thread_id] = {
            "thread_id": thread_id,
            "title": "New chat",
            "created_at": created_at,
            "shown_calls": set(),
            "context": {"order": None, "ticket": None},
            "flag_ticket_id": None,
        }
        return {"thread_id": thread_id, "title": "New chat", "created_at": created_at}

    @app.post("/api/chats/{chat_id}/messages")
    def send_message(chat_id: str, body: MessageRequest) -> dict[str, Any]:
        """Send a customer message and return tool steps plus reply or approval request."""
        chat = app.state.chats.get(chat_id)
        if chat is None:
            raise HTTPException(status_code=404, detail="Chat not found.")
        if chat["title"] == "New chat" and body.message.strip():
            chat["title"] = _clean(body.message.strip())[:32]
        tool_steps: list[dict[str, str]] = []
        return _run_stream(app, chat_id, {"messages": [HumanMessage(body.message)]}, tool_steps)

    @app.post("/api/chats/{chat_id}/approval")
    def submit_approval(chat_id: str, body: ApprovalRequest) -> dict[str, Any]:
        """Approve or reject a pending refund and return the final copilot reply."""
        if chat_id not in app.state.chats:
            raise HTTPException(status_code=404, detail="Chat not found.")
        reason = body.reason.strip()
        if body.decision == "reject" and not reason:
            raise HTTPException(status_code=422, detail="Rejection reason is required.")
        pending = _pending_actions(app.state.agent, chat_id)
        if not pending:
            raise HTTPException(status_code=409, detail="No pending approval for this chat.")
        if len(pending) == 1:
            resume = _resume_decisions(pending[0], body.decision, reason, chat_id, app.state.log_path)
        else:
            resume = {
                item.id: _resume_decisions(item, body.decision, reason, chat_id, app.state.log_path)
                for item in pending
            }
        tool_steps: list[dict[str, str]] = []
        result = _run_stream(app, chat_id, Command(resume=resume), tool_steps)
        result["decision"] = body.decision
        result["reason"] = _clean(reason)
        return result

    @app.get("/api/summary")
    def get_summary() -> dict[str, int]:
        """Return the L7 log summary counts."""
        return summarize_logs(app.state.log_path)

    @app.get("/api/logs")
    def get_logs(last: int = Query(default=20, ge=1, le=200)) -> dict[str, list[dict[str, Any]]]:
        """Return the last N masked log entries."""
        entries = _read_lines(app.state.log_path)[-last:]
        return {"lines": [_clean(entry) for entry in entries]}

    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return app
