"""Customer tickets, handover rules, SQLite desk, and refund ticket actions (T1 to T13)."""

from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.logs import log_event
from copilot.safety import mask_pii

REASONS: dict[str, str] = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

STATUSES: tuple[str, ...] = (
    "open",
    "in_progress",
    "waiting_on_customer",
    "resolved",
    "closed",
)

MOVES: dict[str, tuple[str, ...]] = {
    "open": ("in_progress", "waiting_on_customer", "resolved"),
    "in_progress": ("waiting_on_customer", "resolved"),
    "waiting_on_customer": ("in_progress", "resolved"),
    "resolved": ("closed", "in_progress"),
    "closed": (),
}

_PRIORITY_RANK: dict[str, int] = {"low": 0, "normal": 1, "high": 2, "urgent": 3}

SAFETY_WORDS: tuple[str, ...] = (
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
)

LEGAL_PHRASES: tuple[str, ...] = (
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
)

HUMAN_PHRASES: tuple[str, ...] = (
    "human",
    "real person",
    "talk to someone",
    "talk to a person",
    "customer care",
    "manager",
    "agent se baat",
    "insaan se baat",
    "kisi se baat",
    "banday se baat",
)

_SAFETY_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in SAFETY_WORDS) + r")\b", re.I)


def _normalize_spaces(text: str) -> str:
    """Collapse internal whitespace and lowercase text for phrase matching."""
    return re.sub(r"\s+", " ", text).strip().lower()


def _has_phrase(normalized: str, phrase: str) -> bool:
    """Return True if phrase appears as whole words in normalized text."""
    return re.search(r"\b" + re.escape(phrase) + r"\b", normalized) is not None


def detect_handover(text: str) -> str | None:
    """Return handover reason ('safety', 'legal', 'asked_for_human') or None (T4, T5)."""
    if not text or not text.strip():
        return None
    if _SAFETY_RE.search(text):
        return "safety"
    normalized = _normalize_spaces(text)
    if any(_has_phrase(normalized, phrase) for phrase in LEGAL_PHRASES):
        return "legal"
    if any(_has_phrase(normalized, phrase) for phrase in HUMAN_PHRASES):
        return "asked_for_human"
    return None


def _higher_priority(left: str, right: str | None) -> str:
    """Return the higher priority of two valid levels."""
    if not right or right not in _PRIORITY_RANK:
        return left
    return left if _PRIORITY_RANK[left] >= _PRIORITY_RANK[right] else right


def _now_iso() -> str:
    """Return current local timestamp formatted to seconds."""
    return datetime.now().isoformat(timespec="seconds")


def _row_to_ticket(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite ticket row into a normalized dictionary."""
    data = dict(row)
    data["needs_human"] = bool(data.get("needs_human", 0))
    return data


class TicketDesk:
    """SQLite-backed customer ticket store (T1 to T7, T10, T11)."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._mem_conn: sqlite3.Connection | None = None
        self._init_schema()

    def _connect(self) -> tuple[sqlite3.Connection, bool]:
        """Return (connection, should_close). Keeps :memory: open; closes file connections."""
        if self.db_path == ":memory:":
            if self._mem_conn is None:
                self._mem_conn = sqlite3.connect(":memory:", check_same_thread=False)
                self._mem_conn.row_factory = sqlite3.Row
            return self._mem_conn, False
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn, True

    def _init_schema(self) -> None:
        with self._lock:
            conn, should_close = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS tickets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ticket_id TEXT UNIQUE NOT NULL,
                        customer_id TEXT NOT NULL,
                        order_id TEXT,
                        category TEXT NOT NULL,
                        priority TEXT NOT NULL,
                        status TEXT NOT NULL,
                        reason TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        chat_summary TEXT NOT NULL,
                        language TEXT NOT NULL DEFAULT 'english',
                        needs_human INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        staff_reply TEXT NOT NULL DEFAULT '',
                        internal_note TEXT NOT NULL DEFAULT '',
                        refund_sku TEXT,
                        refund_amount INTEGER,
                        refund_reason TEXT
                    )
                    """
                )
                existing_cols = {
                    row["name"] for row in conn.execute("PRAGMA table_info(tickets)").fetchall()
                }
                migrations = {
                    "language": "TEXT NOT NULL DEFAULT 'english'",
                    "needs_human": "INTEGER NOT NULL DEFAULT 0",
                    "refund_reason": "TEXT",
                }
                for col, col_def in migrations.items():
                    if col not in existing_cols:
                        conn.execute(f"ALTER TABLE tickets ADD COLUMN {col} {col_def}")
                conn.commit()
            finally:
                if should_close:
                    conn.close()

    def _find_open_duplicate(
        self, conn: sqlite3.Connection, customer_id: str, reason: str, order_id: str | None
    ) -> sqlite3.Row | None:
        if order_id:
            return conn.execute(
                """
                SELECT * FROM tickets
                WHERE customer_id = ? AND order_id = ? AND status NOT IN ('resolved', 'closed')
                ORDER BY id ASC LIMIT 1
                """,
                (customer_id, order_id),
            ).fetchone()
        return conn.execute(
            """
            SELECT * FROM tickets
            WHERE customer_id = ? AND order_id IS NULL AND reason = ?
              AND status NOT IN ('resolved', 'closed')
            ORDER BY id ASC LIMIT 1
            """,
            (customer_id, reason),
        ).fetchone()

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
        language: str = "english",
        needs_human: bool = False,
    ) -> dict[str, Any]:
        """Create a new ticket or append a note to an existing open one (T2, T6, T7)."""
        if reason not in REASONS:
            return {"ok": False, "error": f"Unknown ticket reason: {reason}"}
        clean_summary = mask_pii(summary.strip())[:200]
        if not clean_summary:
            return {"ok": False, "error": "Ticket summary must be 1 to 200 characters."}
        clean_chat = mask_pii(chat_summary.strip())[:500]
        final_priority = _higher_priority(REASONS[reason], priority)
        now = _now_iso()

        with self._lock:
            conn, should_close = self._connect()
            try:
                existing = self._find_open_duplicate(conn, customer_id, reason, order_id)
                if existing is not None:
                    prev_note = existing["internal_note"]
                    merged_note = f"{prev_note}\n{clean_summary}".strip() if prev_note else clean_summary
                    conn.execute(
                        "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                        (merged_note, now, existing["ticket_id"]),
                    )
                    conn.commit()
                    return {
                        "ok": True,
                        "ticket_id": existing["ticket_id"],
                        "status": existing["status"],
                        "existing": True,
                    }

                next_num = (
                    conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM tickets").fetchone()[0]
                )
                ticket_id = f"T-{next_num:04d}"
                refund_sku = refund.get("sku") if isinstance(refund, dict) else None
                refund_amount = refund.get("amount") if isinstance(refund, dict) else None
                refund_reason = refund.get("refund_reason") if isinstance(refund, dict) else None
                conn.execute(
                    """
                    INSERT INTO tickets (
                        ticket_id, customer_id, order_id, category, priority, status,
                        reason, summary, chat_summary, language, needs_human,
                        created_at, updated_at, staff_reply, internal_note,
                        refund_sku, refund_amount, refund_reason
                    ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, '', '', ?, ?, ?)
                    """,
                    (
                        ticket_id,
                        customer_id,
                        order_id,
                        category,
                        final_priority,
                        reason,
                        clean_summary,
                        clean_chat,
                        language,
                        1 if needs_human else 0,
                        now,
                        now,
                        refund_sku,
                        refund_amount,
                        refund_reason,
                    ),
                )
                conn.commit()
                return {
                    "ok": True,
                    "ticket_id": ticket_id,
                    "status": "open",
                    "existing": False,
                }
            finally:
                if should_close:
                    conn.close()

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """Return all fields for one ticket as a dict, or None if not found (T2)."""
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        return _row_to_ticket(row) if row is not None else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return customer-visible ticket fields only (T10)."""
        with self._lock:
            conn, should_close = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT ticket_id, status, summary, order_id, staff_reply
                    FROM tickets
                    WHERE customer_id = ?
                    ORDER BY id ASC
                    """,
                    (customer_id,),
                ).fetchall()
            finally:
                if should_close:
                    conn.close()
        return [dict(row) for row in rows]

    def open_tickets(self) -> list[dict[str, Any]]:
        """Return unresolved/unclosed tickets ordered urgent first, then oldest first (T11)."""
        with self._lock:
            conn, should_close = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT * FROM tickets
                    WHERE status NOT IN ('resolved', 'closed')
                    ORDER BY id ASC
                    """
                ).fetchall()
            finally:
                if should_close:
                    conn.close()
        tickets = [_row_to_ticket(row) for row in rows]
        tickets.sort(key=lambda t: -_PRIORITY_RANK.get(str(t["priority"]), 0))
        return tickets

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        """Update a ticket's status if allowed by T3 transition rules."""
        target = (status or "").strip().lower()
        if target not in STATUSES:
            return {"ok": False, "error": f"Unknown status {status!r}."}
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT status FROM tickets WHERE ticket_id = ?", (ticket_id,)
                ).fetchone()
                if row is None:
                    return {"ok": False, "error": f"Ticket {ticket_id} not found."}
                current = row["status"]
                if target not in MOVES[current]:
                    return {
                        "ok": False,
                        "error": f"Cannot change {ticket_id} from {current} to {target}.",
                    }
                conn.execute(
                    "UPDATE tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
                    (target, _now_iso(), ticket_id),
                )
                conn.commit()
                return {"ok": True}
            finally:
                if should_close:
                    conn.close()

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Save a staff reply and mark status `waiting_on_customer` (T11)."""
        clean_reply = mask_pii((text or "").strip())
        if not clean_reply:
            return {"ok": False, "error": "Reply text cannot be empty."}
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT status FROM tickets WHERE ticket_id = ?", (ticket_id,)
                ).fetchone()
                if row is None:
                    return {"ok": False, "error": f"Ticket {ticket_id} not found."}
                if row["status"] == "closed":
                    return {"ok": False, "error": f"Ticket {ticket_id} is closed."}
                conn.execute(
                    """
                    UPDATE tickets
                    SET staff_reply = ?, status = 'waiting_on_customer', updated_at = ?
                    WHERE ticket_id = ?
                    """,
                    (clean_reply, _now_iso(), ticket_id),
                )
                conn.commit()
                return {"ok": True, "ticket_id": ticket_id, "status": "waiting_on_customer"}
            finally:
                if should_close:
                    conn.close()

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        """Append a staff internal note without exposing it to the customer (T11)."""
        clean_note = mask_pii((text or "").strip())
        if not clean_note:
            return {"ok": False, "error": "Note text cannot be empty."}
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT internal_note FROM tickets WHERE ticket_id = ?", (ticket_id,)
                ).fetchone()
                if row is None:
                    return {"ok": False, "error": f"Ticket {ticket_id} not found."}
                prev = row["internal_note"]
                merged = f"{prev}\n{clean_note}".strip() if prev else clean_note
                conn.execute(
                    "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                    (merged, _now_iso(), ticket_id),
                )
                conn.commit()
                return {"ok": True, "ticket_id": ticket_id}
            finally:
                if should_close:
                    conn.close()


def approve_refund_ticket(
    desk: TicketDesk,
    store: Any,
    ticket_id: str,
    log_path: str | None = None,
) -> dict[str, Any]:
    """Re-run all refund rules (R14), pay if eligible, and resolve the ticket (T11, T12)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": f"Ticket {ticket_id} not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {"ok": False, "error": f"Ticket {ticket_id} is already {ticket['status']}."}
    if not ticket.get("order_id") or not ticket.get("refund_sku"):
        return {"ok": False, "error": f"Ticket {ticket_id} is not a refund ticket."}

    reason = str(ticket.get("refund_reason") or "damaged")
    paid = store.issue_refund(ticket["order_id"], ticket["refund_sku"], reason)
    if not paid.get("ok"):
        return {"ok": False, "error": str(paid.get("error", "Refund refused."))}

    desk.add_note(
        ticket_id,
        f"Refund approved: {paid['refund_id']} (Rs {paid['amount']}).",
    )
    desk.set_status(ticket_id, "resolved")

    if log_path:
        log_event(
            log_path,
            "refund_paid",
            customer_id=ticket["customer_id"],
            refund_id=paid["refund_id"],
            amount=paid["amount"],
        )
        log_event(
            log_path,
            "ticket_updated",
            customer_id=ticket["customer_id"],
            ticket_id=ticket_id,
            status="resolved",
        )
    return {"ok": True, "refund_id": paid["refund_id"], "amount": paid["amount"]}


def reject_refund_ticket(
    desk: TicketDesk,
    ticket_id: str,
    reason: str,
    log_path: str | None = None,
) -> dict[str, Any]:
    """Save rejection reason as staff reply and resolve the refund ticket (T11, T12)."""
    ticket = desk.get(ticket_id)
    if ticket is None:
        return {"ok": False, "error": f"Ticket {ticket_id} not found."}
    if ticket["status"] in ("resolved", "closed"):
        return {"ok": False, "error": f"Ticket {ticket_id} is already {ticket['status']}."}

    clean_reason = mask_pii((reason or "").strip()) or "Not approved by staff."
    desk.reply(ticket_id, f"Refund rejected: {clean_reason}")
    desk.set_status(ticket_id, "resolved")

    if log_path:
        log_event(
            log_path,
            "ticket_updated",
            customer_id=ticket["customer_id"],
            ticket_id=ticket_id,
            status="resolved",
        )
    return {"ok": True, "ticket_id": ticket_id, "status": "resolved"}
