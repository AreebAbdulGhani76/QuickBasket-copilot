"""The support chat agent (Feature 2: R24 to R29).

Built with LangChain 1.x `create_agent`. This file never creates a model: it
always uses the model passed in, so tests can pass the fake one (R29).
"""

from __future__ import annotations

import json
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import ToolErrorMiddleware
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from copilot.logs import DEFAULT_LOG_PATH, LogMiddleware, current_thread_id, log_event
from copilot.store import Store

TOOL_NAMES = ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]

BEHAVIOUR_RULES = """\
How you work:
- Use your tools for every order fact (status, items, dates, prices, refunds). Never invent an order fact, a price or a refund amount. If a tool says "not found", say so.
- Before you promise or pay a refund, always call check_refund first. Only call issue_refund when check_refund says it is eligible and the customer wants it.
- Refunds are for one item line at a time. The delivery fee is never refunded.
- Reply in the customer's language: English, Urdu or Roman Urdu (Urdu written in English letters). Keep replies short, friendly and clear.
- Talk only about QuickBasket: orders, products, delivery, refunds and our policies. Politely decline anything else.
- When you cannot solve a problem (a complaint, a late or lost order, cancelling an order, a broken tool), call create_ticket so our staff can follow up, and tell the customer the ticket number.
- Never show full phone numbers, CNIC, email or card numbers, and never ask the customer for them. To find an order, ask for the order ID (like QB-1001).
- You cannot place, change or add to orders. Only say you can do what your tools do."""


def build_system_prompt(store: Store) -> str:
    """The instructions the model reads before every message (R25)."""
    policies = (store.data_dir / "policies.md").read_text(encoding="utf-8").strip()
    return (
        "You are the QuickBasket support copilot. You help QuickBasket support staff answer "
        "customers of QuickBasket, an online grocery and home store in Karachi.\n"
        f"Today's date is {store.today}.\n\n"
        f"{BEHAVIOUR_RULES}\n\n"
        "Our store policies:\n"
        f"{policies}\n"
    )


def _as_text(result: Any) -> str:
    """Give a store result to the model as JSON text."""
    return json.dumps(result, ensure_ascii=False)


def build_tools(store: Store) -> list[Any]:
    """The 5 tools (TECH-REQUIREMENTS section 5), each calling the store method of the same name."""

    @tool
    def get_order(order_id: str) -> str:
        """Look up one QuickBasket order: status, dates, items, delivery fee, total and the customer's note.

        Use it for every question about an order (where is it, what was in it, when was it delivered).

        Args:
            order_id: The order ID as the customer typed it, like "QB-1001", "qb1001" or "#qb-1001".
        """
        order = store.get_order(order_id)
        return _as_text(order) if order is not None else "not found"

    @tool
    def find_products(query: str) -> str:
        """Search QuickBasket products by part of the name or the SKU. Gives up to 5 products with price and stock.

        Use it when the customer asks if we sell something, its price or if it is in stock.

        Args:
            query: A word from the product name (like "rice") or a SKU (like "G-201").
        """
        return _as_text(store.find_products(query))

    @tool
    def check_refund(order_id: str, sku: str, reason: str) -> str:
        """Check if one item line of an order can be refunded, and how much. It pays nothing.

        Always use it before promising or paying a refund.

        Args:
            order_id: The order ID, like "QB-1003".
            sku: The item's SKU in that order, like "E-401" (use get_order to find it).
            reason: One of damaged, wrong_item, missing, expired, not_working, changed_mind.
        """
        return _as_text(store.check_refund(order_id, sku, reason))

    @tool
    def issue_refund(order_id: str, sku: str, reason: str) -> str:
        """Pay a refund for one item line. Staff must approve it. The rules are checked again.

        Use it only after check_refund said the item is eligible and the customer wants the refund.

        Args:
            order_id: The order ID, like "QB-1003".
            sku: The item's SKU in that order, like "E-401".
            reason: One of damaged, wrong_item, missing, expired, not_working, changed_mind.
        """
        return _as_text(store.issue_refund(order_id, sku, reason))

    @tool
    def create_ticket(summary: str, category: str, priority: str, order_id: str | None = None) -> str:
        """Create a ticket for QuickBasket staff when you cannot solve the problem yourself.

        Use it for complaints, late or lost orders, cancellations and anything you cannot fix.

        Args:
            summary: One short line about the problem (1 to 200 characters).
            category: One of order_status, refund, delivery_problem, product_question, complaint, other.
            priority: One of low, normal, high, urgent.
            order_id: The order ID if there is one, like "QB-1017". Leave empty if there is none.
        """
        return _as_text(store.create_ticket(summary, category, priority, order_id))

    return [get_order, find_products, check_refund, issue_refund, create_ticket]


def build_agent(
    model: Any,
    store: Store,
    checkpointer: Any = None,
    log_path: str = DEFAULT_LOG_PATH,
) -> Any:
    """Build the support agent with the 5 tools, the instructions, logging and memory.

    If checkpointer is None, LangGraph's in-memory saver keeps each chat by thread_id.
    """

    def on_tool_error(error: Exception, request: Any) -> str:
        """A broken tool never crashes the chat (R28): log it and tell the model to apologise."""
        name = request.tool_call.get("name", "tool")
        log_event(
            log_path,
            "error",
            level="ERROR",
            thread_id=current_thread_id(getattr(request.runtime, "config", None)),
            where=f"tool:{name}",
            error=f"{type(error).__name__}: {error}",
        )
        return (
            f"Sorry, the {name} tool is not working right now ({type(error).__name__}). "
            "Apologise to the customer and offer to create a ticket so our staff can follow up."
        )

    middleware = [
        LogMiddleware(log_path),  # outermost around tools: sees the error ToolMessage below
        ToolErrorMiddleware(on_tool_error),
    ]
    return create_agent(
        model,
        tools=build_tools(store),
        system_prompt=build_system_prompt(store),
        middleware=middleware,
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver(),
    )
