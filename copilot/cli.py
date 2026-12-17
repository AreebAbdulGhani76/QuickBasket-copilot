"""Terminal commands for staff (R27, L8).

    uv run python -m copilot.cli chat          the staff chat ("new" = new chat, "exit" = stop)
    uv run python -m copilot.cli logs          the log summary
    uv run python -m copilot.cli logs --last 20  the last 20 log lines, easy to read
"""

from __future__ import annotations

import argparse
import sys
import uuid
from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage

from copilot.logs import DEFAULT_LOG_PATH, format_last_lines, log_event, summarize_logs

Output = Callable[[str], None]

SORRY_REPLY = (
    "Sorry, something went wrong on our side. Please try again in a minute, "
    "or I can create a ticket for our staff."
)


def new_thread_id() -> str:
    """A fresh chat ID (R26)."""
    return uuid.uuid4().hex


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _show_tool_steps(chunk: dict[str, Any], out: Output) -> None:
    """Print "...using <tool>" for every tool the model asks for (R27)."""
    for update in chunk.values():
        if not isinstance(update, dict):
            continue
        for message in update.get("messages", []) or []:
            if isinstance(message, AIMessage):
                for call in message.tool_calls:
                    out(f"  ...using {call['name']}")


def _final_reply(agent: Any, thread_id: str) -> str:
    messages = agent.get_state(_config(thread_id)).values.get("messages", [])
    last = messages[-1] if messages else None
    return last.text if isinstance(last, AIMessage) else ""


def run_turn(agent: Any, thread_id: str, text: str, log_path: str, out: Output = print) -> str:
    """Send one message: show tool steps while it works, then the reply once, at the end (R27)."""
    try:
        for chunk in agent.stream(
            {"messages": [HumanMessage(text)]}, _config(thread_id), stream_mode="updates"
        ):
            _show_tool_steps(chunk, out)
        reply = _final_reply(agent, thread_id)
    except Exception as error:  # a model error (like 429) never crashes the chat
        log_event(
            log_path,
            "error",
            level="ERROR",
            thread_id=thread_id,
            where="chat",
            error=f"{type(error).__name__}: {error}",
        )
        reply = SORRY_REPLY
    out(f"copilot> {reply}")
    return reply


def chat_loop(
    agent: Any,
    log_path: str,
    read: Callable[[str], str] = input,
    out: Output = print,
) -> None:
    """The staff chat: 'new' starts a new chat, 'exit' ends (R26, R27)."""
    thread_id = new_thread_id()
    out("QuickBasket copilot. Type 'new' for a new chat, 'exit' to stop.")
    out(f"[chat {thread_id[:8]}]")
    while True:
        try:
            text = read("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text.lower() == "exit":
            break
        if text.lower() == "new":
            thread_id = new_thread_id()
            out(f"[chat {thread_id[:8]}]")
            continue
        run_turn(agent, thread_id, text, log_path, out)
    out("Bye.")


def _use_utf8() -> None:
    """Show Urdu text correctly in the Windows terminal."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main(argv: list[str] | None = None) -> None:
    _use_utf8()
    parser = argparse.ArgumentParser(prog="copilot.cli", description="QuickBasket support copilot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    logs = commands.add_parser("logs", help="show the log summary or the last lines")
    logs.add_argument("--last", type=int, default=None, help="show the last N log lines")
    args = parser.parse_args(argv)

    if args.command == "logs":
        if args.last:
            for line in format_last_lines(DEFAULT_LOG_PATH, args.last):
                print(line)
        else:
            for name, value in summarize_logs(DEFAULT_LOG_PATH).items():
                print(f"{name:<17} {value}")
        return

    from copilot.agent import build_agent
    from copilot.config import get_model
    from copilot.store import Store

    agent = build_agent(get_model(), Store(), log_path=DEFAULT_LOG_PATH)
    chat_loop(agent, DEFAULT_LOG_PATH)


if __name__ == "__main__":
    main()
