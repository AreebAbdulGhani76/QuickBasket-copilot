"""Privacy and input safety (R5; check_input comes in Feature 3)."""

from __future__ import annotations

import re

# Order matters: emails and cards first, so a card number is never read as a
# phone number, and a CNIC never as part of something else.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# 16 digits, maybe in groups of 4 with spaces or dashes.
_CARD = re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)")
# 12345-1234567-1
_CNIC = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")
# 03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX
# (spaces or dashes between the groups are fine).
_PHONE = re.compile(r"(?<![\d+])(?:\+92[ -]?3\d{2}|03\d{2})[ -]?\d{7}(?!\d)")

_RULES: list[tuple[re.Pattern[str], str]] = [
    (_EMAIL, "[EMAIL]"),
    (_CARD, "[CARD]"),
    (_CNIC, "[CNIC]"),
    (_PHONE, "[PHONE]"),
]


def mask_pii(text: str) -> str:
    """Return the text with phones, CNICs, emails and cards replaced by labels (R5).

    Everything else (order IDs, prices, words) stays exactly the same.
    """
    if not text:
        return text
    for pattern, label in _RULES:
        text = pattern.sub(label, text)
    return text
