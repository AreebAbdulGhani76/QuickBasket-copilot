"""Terminal commands for staff (R27, L8).

    uv run python -m copilot.cli chat          the staff chat ("new" = new chat, "exit" = stop)
    uv run python -m copilot.cli logs          the log summary
    uv run python -m copilot.cli logs --last 20  the last 20 log lines, easy to read
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from typing import Any, Callable

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from copilot.logs import DEFAULT_LOG_PATH, format_last_lines, log_event, summarize_logs

Output = Callable[[str], None]
Decision = tuple[str, str]  # ("approve", "") or ("reject", reason)
Approver = Callable[[dict[str, Any]], Decision]

SORRY_REPLY = (
    "Sorry, something went wrong on our side. Please try again in a minute, "
    "or I can create a ticket for our staff."
)


def new_thread_id() -> str:
    """A fresh chat ID (R26)."""
    return uuid.uuid4().hex


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def _show_tool_steps(chunk: dict[str, Any], out: Output, shown: set[str]) -> None:
    """Print "...using <tool>" once for every tool the model asks for (R27).

    After a staff decision the same tool call is streamed again, so each call
    id is remembered in `shown` and printed only once.
    """
    for update in chunk.values():
        if not isinstance(update, dict):
            continue
        for message in update.get("messages", []) or []:
            if isinstance(message, AIMessage):
                for call in message.tool_calls:
                    if call["id"] in shown:
                        continue
                    shown.add(call["id"])
                    out(f"  ...using {call['name']}")


def _final_reply(agent: Any, thread_id: str) -> str:
    messages = agent.get_state(_config(thread_id)).values.get("messages", [])
    last = messages[-1] if messages else None
    return last.text if isinstance(last, AIMessage) else ""


def reject_all(action: dict[str, Any]) -> Decision:
    """The safe default when nobody can decide: never pay."""
    return ("reject", "No staff member approved this refund.")


def staff_approver(store: Any = None, read: Callable[[str], str] = input, out: Output = print) -> Approver:
    """Ask the staff member in the terminal to approve or reject a refund (G8)."""

    def ask(action: dict[str, Any]) -> Decision:
        args = action.get("args", {})
        amount = ""
        if store is not None and action.get("name") == "issue_refund":
            check = store.check_refund(args.get("order_id", ""), args.get("sku", ""), args.get("reason", ""))
            amount = f", amount Rs {check['amount']}" if check["eligible"] else f" (store says: {check['message']})"
        out(
            f"  [approval needed] {action.get('name')}: order {args.get('order_id')}, "
            f"item {args.get('sku')}, reason {args.get('reason')}{amount}"
        )
        while True:
            answer = read("  approve or reject? ").strip().lower()
            if answer in ("approve", "a", "yes", "y"):
                return ("approve", "")
            if answer in ("reject", "r", "no", "n"):
                reason = read("  reason? ").strip() or "Not approved by staff."
                return ("reject", reason)
            out("  Please type approve or reject.")

    return ask


def _pending_actions(agent: Any, thread_id: str) -> list[Any]:
    """The approval pauses waiting in this chat (HumanInTheLoopMiddleware interrupts)."""
    return list(agent.get_state(_config(thread_id)).interrupts)


def _decide(interrupt: Any, approver: Approver, thread_id: str, log_path: str) -> dict[str, Any]:
    """Ask for a decision on every action in one pause, and log each one (L6)."""
    decisions = []
    for action in interrupt.value.get("action_requests", []):
        decision, reason = approver(action)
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


def run_turn(
    agent: Any,
    thread_id: str,
    text: str,
    log_path: str,
    out: Output = print,
    approver: Approver | None = None,
) -> str:
    """Send one message: show tool steps, ask staff when a refund waits, then show the reply once (R27, G8)."""
    approver = approver or reject_all
    payload: Any = {"messages": [HumanMessage(text)]}
    shown: set[str] = set()
    try:
        while True:
            for chunk in agent.stream(payload, _config(thread_id), stream_mode="updates"):
                _show_tool_steps(chunk, out, shown)
            pending = _pending_actions(agent, thread_id)
            if not pending:
                break
            if len(pending) == 1:
                payload = Command(resume=_decide(pending[0], approver, thread_id, log_path))
            else:
                payload = Command(
                    resume={i.id: _decide(i, approver, thread_id, log_path) for i in pending}
                )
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
    store: Any = None,
) -> None:
    """The staff chat: 'new' starts a new chat, 'exit' ends; refunds wait for staff (R26, R27, G8)."""
    approver = staff_approver(store, read, out)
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
        run_turn(agent, thread_id, text, log_path, out, approver)
    out("Bye.")


def _use_utf8() -> None:
    """Show Urdu text correctly in the Windows terminal."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _pinecone_target() -> tuple[str, str]:
    """Return configured Pinecone index name and namespace."""
    from copilot.config import DEFAULT_PINECONE_INDEX
    from copilot.knowledge import DEFAULT_NAMESPACE

    index_name = os.environ.get("PINECONE_INDEX", "").strip() or DEFAULT_PINECONE_INDEX
    namespace = os.environ.get("PINECONE_NAMESPACE", "").strip() or DEFAULT_NAMESPACE
    return index_name, namespace


def _run_search(query: str, min_score: float | None) -> None:
    """Search the Pinecone help index and print readable results."""
    from copilot.config import get_embeddings, get_vector_client
    from copilot.knowledge import DEFAULT_MIN_SCORE, HelpSearch

    index_name, namespace = _pinecone_target()
    cutoff = (
        min_score
        if min_score is not None
        else float(os.environ.get("MIN_SCORE", "").strip() or DEFAULT_MIN_SCORE)
    )
    search = HelpSearch(
        get_vector_client(),
        get_embeddings(),
        collection=index_name,
        min_score=cutoff,
        namespace=namespace,
    )
    result = search.search(query)
    if result["error"]:
        print(f"Error: {result['error']}")
        return
    if not result["found"]:
        print("Not found.")
        return
    for idx, item in enumerate(result["results"], start=1):
        print(f"{idx}. [{item['score']:.4f}] {item['source']} ({item['file']})")
        print(f"   {item['text']}")


def main(argv: list[str] | None = None) -> None:
    _use_utf8()
    parser = argparse.ArgumentParser(prog="copilot.cli", description="QuickBasket support copilot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    logs = commands.add_parser("logs", help="show the log summary or the last lines")
    logs.add_argument("--last", type=int, default=None, help="show the last N log lines")
    commands.add_parser("rebuild-index", help="rebuild the Pinecone help index")
    search_cmd = commands.add_parser("search", help="search the help center")
    search_cmd.add_argument("query", help="question to search in the help center")
    search_cmd.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="override MIN_SCORE cutoff (default from .env or 0.6)",
    )
    args = parser.parse_args(argv)

    if args.command == "logs":
        if args.last:
            for line in format_last_lines(DEFAULT_LOG_PATH, args.last):
                print(line)
        else:
            for name, value in summarize_logs(DEFAULT_LOG_PATH).items():
                print(f"{name:<17} {value}")
        return

    if args.command == "rebuild-index":
        from copilot.config import get_embeddings, get_vector_client
        from copilot.knowledge import build_index

        index_name, namespace = _pinecone_target()
        summary = build_index(
            get_vector_client(),
            get_embeddings(),
            collection=index_name,
            namespace=namespace,
        )
        print(
            f"Indexed {summary['pages']} pages ({summary['chunks']} chunks) into {index_name}."
        )
        return

    if args.command == "search":
        _run_search(args.query, args.min_score)
        return

    from copilot.agent import build_agent
    from copilot.config import get_model
    from copilot.store import Store

    store = Store()
    agent = build_agent(get_model(), store, log_path=DEFAULT_LOG_PATH)
    chat_loop(agent, DEFAULT_LOG_PATH, store=store)


if __name__ == "__main__":
    main()
