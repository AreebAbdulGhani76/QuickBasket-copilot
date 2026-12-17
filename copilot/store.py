"""The store: orders, products, refunds and tickets (Feature 1, R1 to R18).

Plain Python, no AI. Every money rule lives here, so it holds whatever the
model says (R14, G10).
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from copilot.config import store_today
from copilot.safety import mask_pii

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_PRODUCT_RESULTS = 5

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


def _resolve_data_dir(data_dir: str | Path) -> Path:
    """Use data_dir as given; if a relative folder is not found, look next to the project."""
    path = Path(data_dir)
    if not path.is_dir() and not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


class Store:
    """One store with its own tickets and refunds, starting empty (R18)."""

    def __init__(self, data_dir: str | Path = "data", today: str | None = None) -> None:
        folder = _resolve_data_dir(data_dir)
        orders = json.loads((folder / "orders.json").read_text(encoding="utf-8"))
        products = json.loads((folder / "products.json").read_text(encoding="utf-8"))
        self.today: str = today or store_today()
        self._today_date: date = date.fromisoformat(self.today)
        self._orders: dict[str, dict[str, Any]] = {o["order_id"]: o for o in orders}
        self._products: list[dict[str, Any]] = products
        self._products_by_sku: dict[str, dict[str, Any]] = {p["sku"].upper(): p for p in products}
        self._refunds: list[dict[str, Any]] = []
        self._tickets: list[dict[str, Any]] = []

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
