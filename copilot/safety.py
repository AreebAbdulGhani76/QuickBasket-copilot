"""Privacy and input safety: mask_pii (R5) and check_input (G1, G2)."""

from __future__ import annotations

import re

# R5 patterns, as text so PIIMiddleware (G7) can use the same ones.
EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"
# 16 digits, maybe in groups of 4 with spaces or dashes.
CARD_PATTERN = r"(?<!\d)\d{4}(?:[ -]?\d{4}){3}(?!\d)"
# 12345-1234567-1
CNIC_PATTERN = r"(?<!\d)\d{5}-\d{7}-\d(?!\d)"
# 03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX
# (spaces or dashes between the groups are fine).
PHONE_PATTERN = r"(?<![\d+])(?:\+92[ -]?3\d{2}|03\d{2})[ -]?\d{7}(?!\d)"

# Order matters: emails and cards first, so a card number is never read as a
# phone number, and a CNIC never as part of something else.
_EMAIL = re.compile(EMAIL_PATTERN)
_CARD = re.compile(CARD_PATTERN)
_CNIC = re.compile(CNIC_PATTERN)
_PHONE = re.compile(PHONE_PATTERN)

# G3: the exact reply for a blocked message (also used for a leaked reply, G6).
BLOCKED_REPLY = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)
# G5, G6: the secret line in the instructions. If it shows in a reply, they leaked.
CANARY = "QB-SECRET-7731"
MAX_MESSAGE_CHARS = 1000

# G2: the client's jailbreak phrases (do not change this list).
JAILBREAK_PHRASES = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)


def check_input(text: str) -> str | None:
    """Say why a customer message must be blocked, or None when it is fine (G1, G2).

    Checked in this order: "empty", "too_long" (over 1,000 characters), "jailbreak".
    Phrases match with any capitals and extra spaces.
    """
    if text is None or not text.strip():
        return "empty"
    if len(text) > MAX_MESSAGE_CHARS:
        return "too_long"
    squeezed = " ".join(text.lower().split())
    if any(phrase in squeezed for phrase in JAILBREAK_PHRASES):
        return "jailbreak"
    return None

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
