"""Print the 6 "Try it by hand" calls of Feature 1 (assignment Part 7).

Run: uv run python scripts/try_store.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from copilot.safety import mask_pii  # noqa: E402
from copilot.store import Store  # noqa: E402


def main() -> None:
    store = Store(today="2026-12-21")
    order = store.get_order("qb1001")
    print('get_order("qb1001")')
    print(f"  -> {order['order_id']}, {order['status']}, total {order['total']:,}, phone {order['phone']}")
    print('get_order("QB-1018")')
    print(f"  -> note: {store.get_order('QB-1018')['note']}")
    for order_id, sku in [("QB-1003", "E-401"), ("QB-1004", "H-301"), ("QB-1002", "F-104")]:
        result = store.check_refund(order_id, sku, "damaged")
        print(f'check_refund("{order_id}", "{sku}", "damaged")')
        print(f"  -> eligible={result['eligible']}, amount={result['amount']:,}: {result['message']}")
    print('mask_pii("Call 0300-1234567")')
    print(f"  -> {mask_pii('Call 0300-1234567')}")


if __name__ == "__main__":
    main()
