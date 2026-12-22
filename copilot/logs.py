"""Structured logs (L1 to L8) and the logging middleware.

One JSON object per line (JSON Lines) in logs/copilot.jsonl, in the format of
TECH-REQUIREMENTS section 6. Every string is masked (R5) and the API key is
never written.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.config import get_config
from langgraph.errors import GraphBubbleUp

from copilot.safety import mask_pii

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
MAX_TEXT = 500
MAX_BLOCKED_TEXT = 200
_GOOGLE_KEY = re.compile(r"AIza[0-9A-Za-z_\-]{10,}")
_PINECONE_KEY = re.compile(r"pcsk_[0-9A-Za-z_\-]{10,}")


def _hide_key(text: str) -> str:
    """Remove API keys from text, whatever they look like."""
    for env_name in ("GOOGLE_API_KEY", "PINECONE_API_KEY"):
        key = os.environ.get(env_name, "").strip()
        if len(key) >= 8:
            text = text.replace(key, "[KEY]")
    text = _GOOGLE_KEY.sub("[KEY]", text)
    return _PINECONE_KEY.sub("[KEY]", text)


def _clean(value: Any) -> Any:
    """Mask personal data and hide the key in every string, also inside dicts and lists."""
    if isinstance(value, str):
        return mask_pii(_hide_key(value))
    if isinstance(value, dict):
        return {str(key): _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _clean(str(value))


def log_event(path: str, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one JSON line for an event and return it as a dict (L1, L2, L4).

    Makes the folder if needed. Hides personal data in every text, also inside
    dicts and lists, and cuts `text` to 500 characters (200 for guardrail_blocked).
    """
    line: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    thread_id = fields.pop("thread_id", None)
    if thread_id is not None:
        line["thread_id"] = str(thread_id)
    customer_id = fields.pop("customer_id", None)
    if customer_id is not None:
        line["customer_id"] = str(customer_id)
    details = _clean(fields)
    if isinstance(details.get("text"), str):
        limit = MAX_BLOCKED_TEXT if event == "guardrail_blocked" else MAX_TEXT
        details["text"] = details["text"][:limit]
    line.update(details)

    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")
    return line


def _read_lines(path: str) -> list[dict[str, Any]]:
    """Read all log lines; a missing file gives an empty list, broken lines are skipped."""
    file = Path(path)
    if not file.exists():
        return []
    lines = []
    for raw in file.read_text(encoding="utf-8").splitlines():
        try:
            lines.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return lines


def summarize_logs(path: str) -> dict[str, int]:
    """Count what happened (L7). A missing file gives all zeros."""
    summary = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    for line in _read_lines(path):
        event = line.get("event")
        if event == "message_in":
            summary["messages_in"] += 1
        elif event == "message_out":
            summary["messages_out"] += 1
        elif event == "tool_call":
            summary["tool_calls"] += 1
            if line.get("ok") is False:
                summary["tool_errors"] += 1
        elif event in ("guardrail_blocked", "prompt_leak_blocked"):
            summary["blocked"] += 1
        elif event == "approval" and line.get("tool") == "issue_refund":
            if line.get("decision") in ("approve", "auto"):
                summary["refunds_approved"] += 1
            elif line.get("decision") == "reject":
                summary["refunds_rejected"] += 1
        if line.get("level") == "ERROR":
            summary["errors"] += 1
    return summary


def _short(value: Any) -> str:
    """Show a detail without JSON brackets: dicts as key=value, lists with commas."""
    if isinstance(value, dict):
        return ", ".join(f"{key}={_short(item)}" for key, item in value.items())
    if isinstance(value, list):
        return ", ".join(_short(item) for item in value)
    text = str(value).replace("\n", " ")
    return text if len(text) <= 80 else text[:77] + "..."


def format_last_lines(path: str, n: int = 20) -> list[str]:
    """The last n log lines in an easy-to-read form (L8)."""
    shown = []
    for line in _read_lines(path)[-n:]:
        thread = str(line.get("thread_id", "-"))[:8]
        details = " | ".join(
            f"{key}: {_short(value)}"
            for key, value in line.items()
            if key not in ("time", "level", "event", "thread_id")
        )
        shown.append(
            f"{line.get('time', '?')}  {line.get('level', '?'):<7}  {line.get('event', '?'):<19}  "
            f"[{thread}]  {details}"
        )
    return shown


def current_thread_id(config: dict[str, Any] | None = None) -> str | None:
    """The chat's thread_id from the run config (or the current run, if none is given)."""
    try:
        config = config if config is not None else get_config()
    except RuntimeError:
        return None
    return (config or {}).get("configurable", {}).get("thread_id")


def current_customer_id(runtime: Any = None) -> str | None:
    """Return customer_id from runtime.context if present, else None."""
    context = getattr(runtime, "context", None)
    customer_id = getattr(context, "customer_id", None)
    return str(customer_id) if customer_id else None


class LogMiddleware(AgentMiddleware):
    """Logs message_in, message_out and every tool call (L3, L5, A12)."""

    def __init__(self, log_path: str = DEFAULT_LOG_PATH) -> None:
        super().__init__()
        self.log_path = log_path

    def before_agent(self, state: dict[str, Any], runtime: Any) -> None:
        last = state["messages"][-1] if state.get("messages") else None
        if isinstance(last, HumanMessage):  # not when a run is resumed (Feature 3)
            log_event(
                self.log_path,
                "message_in",
                thread_id=current_thread_id(),
                customer_id=current_customer_id(runtime),
                text=last.text,
                chars=len(last.text),
            )
        return None

    def after_agent(self, state: dict[str, Any], runtime: Any) -> None:
        last = state["messages"][-1] if state.get("messages") else None
        if isinstance(last, AIMessage) and not last.tool_calls:
            log_event(
                self.log_path,
                "message_out",
                thread_id=current_thread_id(),
                customer_id=current_customer_id(runtime),
                text=last.text,
            )
        return None

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        name = request.tool_call.get("name", "?")
        args = request.tool_call.get("args", {})
        runtime = getattr(request, "runtime", None)
        thread_id = current_thread_id(getattr(runtime, "config", None))
        customer_id = current_customer_id(runtime)
        started = time.perf_counter()
        try:
            result = handler(request)
        except GraphBubbleUp:  # interrupts and other control flow are not errors
            raise
        except Exception:
            self._log_tool(thread_id, customer_id, name, args, False, started)
            raise
        ok = not (isinstance(result, ToolMessage) and result.status == "error")
        self._log_tool(thread_id, customer_id, name, args, ok, started)
        return result

    def _log_tool(
        self,
        thread_id: str | None,
        customer_id: str | None,
        name: str,
        args: Any,
        ok: bool,
        started: float,
    ) -> None:
        log_event(
            self.log_path,
            "tool_call",
            thread_id=thread_id,
            customer_id=customer_id,
            tool=name,
            args=args,
            ok=ok,
            ms=int((time.perf_counter() - started) * 1000),
        )
