"""Customer tickets and handover rules (minimal interface for Feature 5, expanded in Feature 6)."""

from __future__ import annotations

import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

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


class TicketDesk:
    """SQLite-backed customer ticket store (minimal Feature 5 interface)."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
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
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    staff_reply TEXT NOT NULL DEFAULT '',
                    internal_note TEXT NOT NULL DEFAULT '',
                    refund_sku TEXT,
                    refund_amount INTEGER
                )
                """
            )
            self._conn.commit()

    def _find_open_duplicate(
        self, customer_id: str, reason: str, order_id: str | None
    ) -> sqlite3.Row | None:
        if order_id:
            return self._conn.execute(
                """
                SELECT * FROM tickets
                WHERE customer_id = ? AND order_id = ? AND status NOT IN ('resolved', 'closed')
                ORDER BY id ASC LIMIT 1
                """,
                (customer_id, order_id),
            ).fetchone()
        return self._conn.execute(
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
    ) -> dict[str, Any]:
        """Create a new ticket or append a note to an existing open one (T2, T7)."""
        if reason not in REASONS:
            return {"ok": False, "error": f"Unknown ticket reason: {reason}"}
        clean_summary = mask_pii(summary.strip())[:200]
        if not clean_summary:
            return {"ok": False, "error": "Ticket summary must be 1 to 200 characters."}
        clean_chat = mask_pii(chat_summary.strip())[:500]
        final_priority = _higher_priority(REASONS[reason], priority)
        now = _now_iso()

        with self._lock:
            existing = self._find_open_duplicate(customer_id, reason, order_id)
            if existing is not None:
                prev_note = existing["internal_note"]
                merged_note = f"{prev_note}\n{clean_summary}".strip() if prev_note else clean_summary
                self._conn.execute(
                    "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                    (merged_note, now, existing["ticket_id"]),
                )
                self._conn.commit()
                return {
                    "ok": True,
                    "ticket_id": existing["ticket_id"],
                    "status": existing["status"],
                    "existing": True,
                }

            next_num = (
                self._conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM tickets").fetchone()[0]
            )
            ticket_id = f"T-{next_num:04d}"
            refund_sku = refund.get("sku") if isinstance(refund, dict) else None
            refund_amount = refund.get("amount") if isinstance(refund, dict) else None
            self._conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, customer_id, order_id, category, priority, status,
                    reason, summary, chat_summary, created_at, updated_at,
                    staff_reply, internal_note, refund_sku, refund_amount
                ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, '', '', ?, ?)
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
                    now,
                    now,
                    refund_sku,
                    refund_amount,
                ),
            )
            self._conn.commit()
            return {
                "ok": True,
                "ticket_id": ticket_id,
                "status": "open",
                "existing": False,
            }

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        """Return all fields for one ticket as a dict, or None if not found."""
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        """Return customer-visible ticket fields only (T10)."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ticket_id, status, summary, order_id, staff_reply
                FROM tickets
                WHERE customer_id = ?
                ORDER BY id ASC
                """,
                (customer_id,),
            ).fetchall()
        return [dict(row) for row in rows]
