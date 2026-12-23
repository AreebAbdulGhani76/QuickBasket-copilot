"""The store: orders, products, refunds and tickets (Feature 1, R1 to R18).

Plain Python, no AI. Every money rule lives here, so it holds whatever the
model says (R14, G10).
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
import threading
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_PRODUCT_RESULTS = 5

# R10: which reasons fit which product category.
REASON_CATEGORIES: dict[str, set[str]] = {
    "damaged": {"fresh", "grocery", "household", "electronics"},
    "wrong_item": {"fresh", "grocery", "household", "electronics"},
    "missing": {"fresh", "grocery", "household", "electronics"},
    "expired": {"fresh", "grocery"},
    "not_working": {"electronics"},
    "changed_mind": {"grocery", "household"},
}
# R11: days allowed after the delivery day (day 0).
FRESH_DAYS = 1
OTHER_DAYS = 7

# R15, R16: tickets.
MAX_SUMMARY_CHARS = 200
TICKET_CATEGORIES = ("order_status", "refund", "delivery_problem", "product_question", "complaint", "other")
TICKET_PRIORITIES = ("low", "normal", "high", "urgent")

# R1: optional "#", "QB", optional space or dash, 4 digits. The whole text only.
_ORDER_ID = re.compile(r"#?qb[ -]?(\d{4})", re.IGNORECASE)


def normalize_order_id(text: str) -> str | None:
    """Turn qb1001, QB 1001 or #qb-1001 into "QB-1001"; None if it is not an order ID (R1)."""
    if not isinstance(text, str):
        return None
    match = _ORDER_ID.fullmatch(text.strip())
    return f"QB-{match.group(1)}" if match else None


def mask_phone(phone: str) -> str:
    """Show only the first 4 and the last 2 digits, like 0300-*****67 (R3)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 7:
        return "*" * len(digits)
    return f"{digits[:4]}-{'*' * (len(digits) - 6)}{digits[-2:]}"


def normalize_reason(reason: str) -> str:
    """Turn "Wrong item" or "WRONG-ITEM" into "wrong_item" (R9)."""
    return re.sub(r"[\s\-_]+", "_", (reason or "").strip().lower())


def _refusal(message: str) -> dict[str, Any]:
    return {"eligible": False, "amount": 0, "message": message}


def _resolve_data_dir(data_dir: str | Path) -> Path:
    """Use data_dir as given; if a relative folder is not found, look next to the project."""
    path = Path(data_dir)
    if not path.is_dir() and not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


class Store:
    """One store with its own tickets and refunds, starting empty (R18, X3)."""

    def __init__(
        self,
        data_dir: str | Path = "data",
        today: str | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        folder = _resolve_data_dir(data_dir)
        self.data_dir: Path = folder
        orders = json.loads((folder / "orders.json").read_text(encoding="utf-8"))
        products = json.loads((folder / "products.json").read_text(encoding="utf-8"))
        self.today: str = today or store_today()
        self._today_date: date = date.fromisoformat(self.today)
        self._orders: dict[str, dict[str, Any]] = {o["order_id"]: o for o in orders}
        self._products: list[dict[str, Any]] = products
        self._products_by_sku: dict[str, dict[str, Any]] = {p["sku"].upper(): p for p in products}
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []
        self._db_path: str | None = str(db_path) if db_path is not None else None
        self._db_lock = threading.Lock()
        self._mem_conn: sqlite3.Connection | None = None
        if self._db_path is not None:
            self._init_db(self._db_path)

    def _connect(self) -> tuple[sqlite3.Connection, bool]:
        """Return (connection, should_close). Keeps :memory: open; closes file connections."""
        assert self._db_path is not None
        if self._db_path == ":memory:":
            if self._mem_conn is None:
                self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._mem_conn.row_factory = sqlite3.Row
            return self._mem_conn, False
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn, True

    def _init_db(self, db_path: str) -> None:
        """Initialize SQLite tables for refunds and tickets and load existing rows (X3)."""
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._db_lock:
            conn, should_close = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS store_refunds (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        refund_id TEXT UNIQUE NOT NULL,
                        order_id TEXT NOT NULL,
                        sku TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        amount INTEGER NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS store_tickets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ticket_id TEXT UNIQUE NOT NULL,
                        summary TEXT NOT NULL,
                        category TEXT NOT NULL,
                        priority TEXT NOT NULL,
                        order_id TEXT
                    )
                    """
                )
                conn.commit()
                refund_rows = conn.execute(
                    "SELECT refund_id, order_id, sku, reason, amount FROM store_refunds ORDER BY id ASC"
                ).fetchall()
                ticket_rows = conn.execute(
                    "SELECT ticket_id, summary, category, priority, order_id FROM store_tickets ORDER BY id ASC"
                ).fetchall()
            finally:
                if should_close:
                    conn.close()
        self._refunds = [dict(row) for row in refund_rows]
        self._tickets = [dict(row) for row in ticket_rows]

    # ---------- orders (R1 to R4) ----------

    def _raw_order(self, order_id: str) -> dict[str, Any] | None:
        normalized = normalize_order_id(order_id)
        return self._orders.get(normalized) if normalized else None

    def _item_with_product(self, item: dict[str, Any]) -> dict[str, Any]:
        product = self._products_by_sku.get(item["sku"].upper(), {})
        return {
            "sku": item["sku"],
            "name": product.get("name", ""),
            "category": product.get("category", ""),
            "qty": item["qty"],
            "price": item["price"],
            "line_total": item["qty"] * item["price"],
        }

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        """Look up an order in any typed form; phone and note are masked (R2 to R4)."""
        order = self._raw_order(order_id)
        if order is None:
            return None
        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": mask_phone(order["phone"]),
            "area": order["area"],
            "note": mask_pii(order.get("note") or ""),
            "status": order["status"],
            "placed_on": order.get("placed_on"),
            "delivered_on": order.get("delivered_on"),
            "items": [self._item_with_product(item) for item in order["items"]],
            "delivery_fee": order["delivery_fee"],
            "total": order["total"],
        }

    # ---------- products (R6) ----------

    def find_products(self, query: str) -> list[dict[str, Any]]:
        """Find up to 5 products whose name or SKU contains the query, any capitals (R6)."""
        text = (query or "").strip().lower()
        if not text:
            return []
        found = [
            {
                "sku": p["sku"],
                "name": p["name"],
                "category": p["category"],
                "price": p["price"],
                "in_stock": p["in_stock"],
            }
            for p in self._products
            if text in p["name"].lower() or text in p["sku"].lower()
        ]
        return found[:MAX_PRODUCT_RESULTS]

    # ---------- refunds (R7 to R14) ----------

    def _is_refunded(self, order_id: str, sku: str) -> bool:
        return any(
            r["order_id"] == order_id and r["sku"].upper() == sku.upper() for r in self._refunds
        )

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Say if an item line can be refunded and how much (R7 to R13). Changes nothing."""
        order = self._raw_order(order_id)
        if order is None:
            return _refusal(f"Order {order_id!r} not found.")
        oid = order["order_id"]
        if order["status"] != "delivered":  # R7
            return _refusal(
                f"Order {oid} is {order['status']}. Only delivered orders can get a refund."
            )
        item = next((i for i in order["items"] if i["sku"].upper() == (sku or "").strip().upper()), None)
        if item is None:  # R8
            return _refusal(f"Item {sku!r} is not in order {oid}.")
        sku_code = item["sku"]
        why = normalize_reason(reason)
        if why not in REASON_CATEGORIES:  # R9
            allowed = ", ".join(REASON_CATEGORIES)
            return _refusal(f"Reason {reason!r} is not accepted. Reasons: {allowed}.")
        category = self._products_by_sku.get(sku_code.upper(), {}).get("category", "")
        if category not in REASON_CATEGORIES[why]:  # R10
            return _refusal(f"Reason {why} does not apply to {category} items like {sku_code}.")
        delivered_on = order.get("delivered_on")
        if not delivered_on:
            return _refusal(f"Order {oid} has no delivery date, so the time limit cannot be checked.")
        days = (self._today_date - date.fromisoformat(delivered_on)).days
        limit = FRESH_DAYS if category == "fresh" else OTHER_DAYS
        if days > limit:  # R11
            return _refusal(
                f"Too late: {sku_code} was delivered {days} days ago; "
                f"{category} items can be refunded within {limit} day(s)."
            )
        if self._is_refunded(oid, sku_code):  # R13
            return _refusal(f"Item {sku_code} in order {oid} has already been refunded.")
        amount = item["qty"] * item["price"]  # R12: never the delivery fee
        return {
            "eligible": True,
            "amount": amount,
            "message": f"{sku_code} in order {oid} can be refunded for {why}: Rs {amount}.",
        }

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        """Pay a refund for one item line after checking every rule again (R14).

        A refused attempt does not use a refund number.
        """
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}
        order = self._raw_order(order_id)
        item = next(i for i in order["items"] if i["sku"].upper() == sku.strip().upper())
        refund = {
            "refund_id": f"RF-{len(self._refunds) + 1:04d}",
            "order_id": order["order_id"],
            "sku": item["sku"],
            "reason": normalize_reason(reason),
            "amount": check["amount"],
        }
        self._refunds.append(refund)
        if self._db_path is not None:
            with self._db_lock:
                conn, should_close = self._connect()
                try:
                    conn.execute(
                        """
                        INSERT INTO store_refunds (refund_id, order_id, sku, reason, amount)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            refund["refund_id"],
                            refund["order_id"],
                            refund["sku"],
                            refund["reason"],
                            refund["amount"],
                        ),
                    )
                    conn.commit()
                finally:
                    if should_close:
                        conn.close()
        return {"ok": True, "refund_id": refund["refund_id"], "amount": refund["amount"]}

    def list_refunds(self) -> list[dict[str, Any]]:
        """All refunds paid by this store, oldest first (a copy)."""
        return copy.deepcopy(self._refunds)

    # ---------- tickets (R15 to R17) ----------

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a ticket for the staff (R15 to R17). A refused ticket uses no number."""
        text = (summary or "").strip()
        if not 1 <= len(text) <= MAX_SUMMARY_CHARS:
            return {"ok": False, "error": f"The summary must be 1 to {MAX_SUMMARY_CHARS} characters."}
        kind = (category or "").strip().lower()
        if kind not in TICKET_CATEGORIES:
            return {"ok": False, "error": f"Unknown category {category!r}. Use one of: {', '.join(TICKET_CATEGORIES)}."}
        level = (priority or "").strip().lower()
        if level not in TICKET_PRIORITIES:
            return {"ok": False, "error": f"Unknown priority {priority!r}. Use one of: {', '.join(TICKET_PRIORITIES)}."}
        linked_order: str | None = None
        if order_id is not None and str(order_id).strip():
            order = self._raw_order(str(order_id))
            if order is None:
                return {"ok": False, "error": f"Order {order_id!r} not found."}
            linked_order = order["order_id"]
        ticket = {
            "ticket_id": f"T-{len(self._tickets) + 1:04d}",
            "summary": text,
            "category": kind,
            "priority": level,
            "order_id": linked_order,
        }
        self._tickets.append(ticket)
        if self._db_path is not None:
            with self._db_lock:
                conn, should_close = self._connect()
                try:
                    conn.execute(
                        """
                        INSERT INTO store_tickets (ticket_id, summary, category, priority, order_id)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            ticket["ticket_id"],
                            ticket["summary"],
                            ticket["category"],
                            ticket["priority"],
                            ticket["order_id"],
                        ),
                    )
                    conn.commit()
                finally:
                    if should_close:
                        conn.close()
        return {"ok": True, "ticket_id": ticket["ticket_id"]}

    def list_tickets(self) -> list[dict[str, Any]]:
        """All tickets of this store, oldest first (a copy)."""
        return copy.deepcopy(self._tickets)
