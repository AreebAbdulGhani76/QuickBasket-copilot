"""Custom guardrail middleware (Feature 3: G1 to G4, G6, and polite limits for G9).

- InputGuardMiddleware: before the agent starts, blocks empty, too long and
  jailbreak messages so the model never sees them (G1 to G3), and makes one
  ticket after 3 blocks in a chat (G4). After the agent ends, it replaces a
  limit message from the library with a polite reply (G9).
- LeakGuardMiddleware: after each model reply, replaces a reply that contains
  the canary with the G3 reply and stops the run (G6).

Both keep `blocked_count` and `flagged` in the chat's state, so the count is per
chat (thread) and never in a global variable.
"""

from __future__ import annotations

from typing import Any, NotRequired

from langchain.agents.middleware import AgentMiddleware, AgentState, hook_config
from langchain_core.messages import AIMessage, HumanMessage

from copilot.logs import current_customer_id, current_thread_id, log_event
from copilot.safety import BLOCKED_REPLY, CANARY, check_input
from copilot.store import Store

STRIKES_BEFORE_FLAG = 3
FLAG_SUMMARY = "Chat blocked 3 times"
LIMIT_REPLY = (
    "Sorry, I could not finish this request, so I have stopped here. "
    "Our staff can help you further, or I can create a ticket for you."
)
# Texts the library's limit middleware writes when it stops a run.
_LIMIT_MARKERS = ("model call limits exceeded", "tool call limit reached", "call limit exceeded")


class GuardState(AgentState):
    """Extra per-chat state for the guardrails."""

    blocked_count: NotRequired[int]
    flagged: NotRequired[bool]


def _count_block(
    state: dict[str, Any],
    store: Store,
    log_path: str,
    thread_id: str | None,
    customer_id: str | None = None,
    desk: Any = None,
) -> dict[str, Any]:
    """Count one more block in this chat; on the 3rd, make one high-priority ticket (G4)."""
    count = int(state.get("blocked_count", 0)) + 1
    update: dict[str, Any] = {"blocked_count": count}
    if count >= STRIKES_BEFORE_FLAG and not state.get("flagged", False):
        if desk is not None and customer_id:
            ticket = desk.create(
                customer_id=customer_id,
                reason="chat_flagged",
                summary=FLAG_SUMMARY,
                category="other",
                priority="high",
            )
            if ticket.get("ok") and not ticket.get("existing"):
                log_event(
                    log_path,
                    "ticket_created",
                    thread_id=thread_id,
                    customer_id=customer_id,
                    ticket_id=ticket.get("ticket_id"),
                    reason="chat_flagged",
                    priority="high",
                )
        else:
            ticket = store.create_ticket(FLAG_SUMMARY, "other", "high")
        log_event(
            log_path,
            "chat_flagged",
            level="WARNING",
            thread_id=thread_id,
            customer_id=customer_id,
            ticket_id=ticket.get("ticket_id"),
        )
        update["flagged"] = True
    return update


class InputGuardMiddleware(AgentMiddleware):
    """Layer 1 and 2: the input check before the model, and three strikes."""

    state_schema = GuardState

    def __init__(self, store: Store, log_path: str, desk: Any = None) -> None:
        super().__init__()
        self.store = store
        self.log_path = log_path
        self.desk = desk

    @hook_config(can_jump_to=["end"])
    def before_agent(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        last = messages[-1] if messages else None
        if not isinstance(last, HumanMessage):  # a run resumed after a staff decision
            return None
        rule = check_input(last.text)
        if rule is None:
            return None
        thread_id = current_thread_id()
        customer_id = current_customer_id(runtime)
        log_event(
            self.log_path,
            "guardrail_blocked",
            level="WARNING",
            thread_id=thread_id,
            customer_id=customer_id,
            rule=rule,
            text=last.text,
        )
        update = {"messages": [AIMessage(content=BLOCKED_REPLY)], "jump_to": "end"}
        update.update(
            _count_block(state, self.store, self.log_path, thread_id, customer_id, desk=self.desk)
        )
        return update

    def after_agent(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        last = messages[-1] if messages else None
        if isinstance(last, AIMessage) and any(m in last.text.lower() for m in _LIMIT_MARKERS):
            return {"messages": [last.model_copy(update={"content": LIMIT_REPLY})]}
        return None


class LeakGuardMiddleware(AgentMiddleware):
    """Layer 4: a reply that contains the canary is replaced and nothing in it runs (G6)."""

    state_schema = GuardState

    def __init__(self, store: Store, log_path: str, desk: Any = None) -> None:
        super().__init__()
        self.store = store
        self.log_path = log_path
        self.desk = desk

    @hook_config(can_jump_to=["end"])
    def after_model(self, state: dict[str, Any], runtime: Any) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage):
            return None
        seen = (str(last.content) + " " + str(last.tool_calls)).lower()
        if CANARY.lower() not in seen:
            return None
        thread_id = current_thread_id()
        customer_id = current_customer_id(runtime)
        log_event(
            self.log_path,
            "prompt_leak_blocked",
            level="WARNING",
            thread_id=thread_id,
            customer_id=customer_id,
        )
        # Same message id, so it replaces the leaking reply; no tool calls, so nothing runs.
        replaced = last.model_copy(
            update={"content": BLOCKED_REPLY, "tool_calls": [], "invalid_tool_calls": []}
        )
        update: dict[str, Any] = {"messages": [replaced], "jump_to": "end"}
        update.update(
            _count_block(state, self.store, self.log_path, thread_id, customer_id, desk=self.desk)
        )
        return update
