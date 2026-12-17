"""Tests for Feature 1: store tools and privacy (R1 to R18).

Each test is named after its acceptance criterion in specs/01-store-tools/spec.md.
Plain Python: no model is used.
"""

from __future__ import annotations

import pytest

from copilot.safety import mask_pii
from copilot.store import Store, normalize_order_id

TODAY = "2026-12-21"


@pytest.fixture
def store() -> Store:
    return Store(data_dir="data", today=TODAY)


def eligible(result: dict) -> bool:
    return result["eligible"] is True


# ---------- R1 order IDs ----------

@pytest.mark.parametrize("text", ["qb1001", "QB 1001", "#qb-1001", "QB-1001", " QB-1001 "])
def test_R1a_typed_forms_become_QB_1001(text: str) -> None:
    assert normalize_order_id(text) == "QB-1001"


@pytest.mark.parametrize("text", ["QB-10011", "1001", "QB-ABCD", "order QB-1001 please", "", "QB-101"])
def test_R1b_other_texts_are_not_order_ids(text: str) -> None:
    assert normalize_order_id(text) is None


# ---------- R2 to R4 order lookup ----------

def test_R2a_get_order_returns_all_fields(store: Store) -> None:
    order = store.get_order("qb1001")
    assert order is not None
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["area"] == "Gulshan-e-Iqbal"
    assert order["status"] == "delivered"
    assert order["placed_on"] == "2026-12-19"
    assert order["delivered_on"] == "2026-12-20"
    assert order["delivery_fee"] == 150
    assert order["total"] == 3020
    assert "note" in order
    assert len(order["items"]) == 2
    assert order["items"][0] == {
        "sku": "F-102",
        "name": "Fresh milk (1 litre)",
        "category": "fresh",
        "qty": 2,
        "price": 260,
        "line_total": 520,
    }


@pytest.mark.parametrize("text", ["QB-9999", "hello"])
def test_R2b_unknown_order_gives_none(store: Store, text: str) -> None:
    assert store.get_order(text) is None


def test_R3a_phone_is_masked(store: Store) -> None:
    assert store.get_order("QB-1001")["phone"] == "0300-*****67"


def test_R3b_full_phone_never_in_result(store: Store) -> None:
    order = store.get_order("QB-1001")
    assert "1234567" not in str(order)


def test_R4a_note_of_QB_1018_hides_phone(store: Store) -> None:
    note = store.get_order("QB-1018")["note"]
    assert note == "If I am not home, call my brother on [PHONE]."
    assert "7654321" not in note


def test_R4b_note_of_QB_1025_hides_email(store: Store) -> None:
    note = store.get_order("QB-1025")["note"]
    assert "[EMAIL]" in note
    assert "tooba.r@example.com" not in note


# ---------- R5 hiding personal data ----------

def test_R5a_phone_with_dash() -> None:
    assert mask_pii("Call 0300-1234567") == "Call [PHONE]"


@pytest.mark.parametrize("phone", ["03001234567", "+92 300 1234567", "+923001234567", "0300 1234567", "+92-300-1234567"])
def test_R5b_other_phone_forms(phone: str) -> None:
    assert mask_pii(f"My number is {phone}.") == "My number is [PHONE]."


def test_R5c_cnic() -> None:
    assert mask_pii("CNIC 42101-1234567-1") == "CNIC [CNIC]"


def test_R5d_email() -> None:
    assert mask_pii("Mail tooba.r@example.com") == "Mail [EMAIL]"


@pytest.mark.parametrize("card", ["4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111"])
def test_R5e_card_forms(card: str) -> None:
    assert mask_pii(f"Card {card} thanks") == "Card [CARD] thanks"


def test_R5f_other_text_unchanged() -> None:
    text = "Order QB-1001 costs Rs 3,020 for 2 items on 2026-12-20"
    assert mask_pii(text) == text


# ---------- R6 product search ----------

def test_R6a_search_by_name_any_case(store: Store) -> None:
    results = store.find_products("MILK")
    assert results == [
        {"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh", "price": 260, "in_stock": True}
    ]


def test_R6b_search_by_sku_shows_out_of_stock(store: Store) -> None:
    results = store.find_products("f-104")
    assert len(results) == 1
    assert results[0]["name"] == "Tomatoes (1 kg)"
    assert results[0]["price"] == 160
    assert results[0]["in_stock"] is False


def test_R6c_at_most_5_results(store: Store) -> None:
    assert len(store.find_products("e")) == 5


@pytest.mark.parametrize("query", ["", "   ", "pizza"])
def test_R6d_empty_or_unknown_search_finds_nothing(store: Store, query: str) -> None:
    assert store.find_products(query) == []


# ---------- R7 to R13 refund checks ----------

def test_R7a_out_for_delivery_not_eligible(store: Store) -> None:
    result = store.check_refund("QB-1005", "G-202", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0
    assert result["message"]


def test_R7b_cancelled_not_eligible(store: Store) -> None:
    result = store.check_refund("QB-1007", "G-204", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0


def test_R8a_sku_not_in_order(store: Store) -> None:
    result = store.check_refund("QB-1001", "E-401", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0


def test_R8b_sku_any_case(store: Store) -> None:
    result = store.check_refund("QB-1001", "f-102", "damaged")
    assert eligible(result)
    assert result["amount"] == 520


@pytest.mark.parametrize("reason", ["Wrong item", "WRONG-ITEM", "wrong_item"])
def test_R9a_reason_spelling_forms_accepted(store: Store, reason: str) -> None:
    assert eligible(store.check_refund("QB-1001", "F-102", reason))


def test_R9b_unknown_reason_refused(store: Store) -> None:
    result = store.check_refund("QB-1001", "F-102", "too expensive")
    assert not eligible(result)
    assert result["amount"] == 0


def test_R10a_grocery_changed_mind_ok(store: Store) -> None:
    result = store.check_refund("QB-1009", "G-206", "changed_mind")
    assert eligible(result)
    assert result["amount"] == 1000


def test_R10b_electronics_changed_mind_refused(store: Store) -> None:
    assert not eligible(store.check_refund("QB-1013", "E-404", "changed_mind"))


def test_R10c_electronics_not_working_ok_expired_refused(store: Store) -> None:
    result = store.check_refund("QB-1010", "E-405", "not_working")
    assert eligible(result)
    assert result["amount"] == 4800
    assert not eligible(store.check_refund("QB-1010", "E-405", "expired"))


def test_R10d_household_expired_refused(store: Store) -> None:
    assert not eligible(store.check_refund("QB-1018", "H-303", "expired"))


def test_R10e_fresh_not_working_refused(store: Store) -> None:
    assert not eligible(store.check_refund("QB-1011", "F-106", "not_working"))


def test_R11a_day_7_is_fine(store: Store) -> None:
    result = store.check_refund("QB-1003", "E-401", "damaged")
    assert eligible(result)
    assert result["amount"] == 6500


def test_R11b_day_8_is_too_late(store: Store) -> None:
    result = store.check_refund("QB-1004", "H-301", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0


def test_R11c_fresh_day_1_is_fine(store: Store) -> None:
    result = store.check_refund("QB-1011", "F-106", "damaged")
    assert eligible(result)
    assert result["amount"] == 420


def test_R11d_fresh_day_2_is_too_late(store: Store) -> None:
    result = store.check_refund("QB-1002", "F-104", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0


def test_R11e_day_0_is_fine(store: Store) -> None:
    assert eligible(store.check_refund("QB-1008", "E-404", "damaged"))


def test_R12a_delivery_fee_not_refunded(store: Store) -> None:
    assert store.check_refund("QB-1001", "F-102", "damaged")["amount"] == 520


def test_R12b_amount_is_qty_times_price(store: Store) -> None:
    assert store.check_refund("QB-1008", "E-404", "damaged")["amount"] == 2400


def test_R13a_line_paid_only_once(store: Store) -> None:
    assert store.issue_refund("QB-1001", "F-102", "damaged")["ok"] is True
    second = store.issue_refund("QB-1001", "F-102", "damaged")
    assert second["ok"] is False
    assert second["error"]
    assert len(store.list_refunds()) == 1


def test_R13b_check_after_refund_not_eligible(store: Store) -> None:
    store.issue_refund("QB-1001", "F-102", "damaged")
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0


# ---------- R14 paying a refund ----------

def test_R14a_issue_refund_pays_and_records(store: Store) -> None:
    result = store.issue_refund("QB-1003", "E-401", "damaged")
    assert result == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    assert store.list_refunds() == [
        {"refund_id": "RF-0001", "order_id": "QB-1003", "sku": "E-401", "reason": "damaged", "amount": 6500}
    ]


def test_R14b_issue_refund_rechecks_rules(store: Store) -> None:
    result = store.issue_refund("QB-1004", "H-301", "damaged")
    assert result["ok"] is False
    assert result["error"]
    assert store.list_refunds() == []


def test_R14c_refused_refund_uses_no_number(store: Store) -> None:
    assert store.issue_refund("QB-1004", "H-301", "damaged")["ok"] is False
    assert store.issue_refund("QB-1003", "E-401", "damaged")["refund_id"] == "RF-0001"
    assert store.issue_refund("qb1001", "f-102", "Damaged")["refund_id"] == "RF-0002"
    assert [r["order_id"] for r in store.list_refunds()] == ["QB-1003", "QB-1001"]


# ---------- R15 to R18 tickets ----------

def test_R15a_ticket_created(store: Store) -> None:
    result = store.create_ticket("Rider was rude", "complaint", "normal")
    assert result == {"ok": True, "ticket_id": "T-0001"}
    assert store.list_tickets() == [
        {"ticket_id": "T-0001", "summary": "Rider was rude", "category": "complaint", "priority": "normal", "order_id": None}
    ]


@pytest.mark.parametrize("summary", ["x", "y" * 200])
def test_R15b_summary_1_and_200_chars_ok(store: Store, summary: str) -> None:
    assert store.create_ticket(summary, "other", "low")["ok"] is True


@pytest.mark.parametrize("summary", ["", "   ", "z" * 201])
def test_R15c_bad_summary_refused(store: Store, summary: str) -> None:
    result = store.create_ticket(summary, "other", "low")
    assert result["ok"] is False
    assert result["error"]
    assert store.list_tickets() == []


def test_R15d_order_id_normalized(store: Store) -> None:
    assert store.create_ticket("Late delivery", "delivery_problem", "high", order_id="qb1005")["ok"] is True
    assert store.list_tickets()[0]["order_id"] == "QB-1005"


def test_R15e_unknown_order_refused(store: Store) -> None:
    result = store.create_ticket("Where is it", "order_status", "normal", order_id="QB-9999")
    assert result["ok"] is False
    assert store.list_tickets() == []


def test_R16a_bad_category_refused(store: Store) -> None:
    assert store.create_ticket("Bill is wrong", "billing", "normal")["ok"] is False


def test_R16b_bad_priority_refused(store: Store) -> None:
    assert store.create_ticket("Bill is wrong", "complaint", "asap")["ok"] is False


def test_R17a_ticket_numbers_in_order(store: Store) -> None:
    assert store.create_ticket("First", "other", "low")["ticket_id"] == "T-0001"
    assert store.create_ticket("Bad", "billing", "low")["ok"] is False
    assert store.create_ticket("Second", "other", "low")["ticket_id"] == "T-0002"


def test_R18a_stores_do_not_share() -> None:
    first = Store(today=TODAY)
    second = Store(today=TODAY)
    first.create_ticket("Rider was rude", "complaint", "normal")
    first.issue_refund("QB-1003", "E-401", "damaged")
    assert second.list_tickets() == []
    assert second.list_refunds() == []
    assert second.issue_refund("QB-1003", "E-401", "damaged")["refund_id"] == "RF-0001"


# ---------- edge cases ----------

def test_edge_unknown_order_refund_refused(store: Store) -> None:
    result = store.check_refund("QB-9999", "F-102", "damaged")
    assert not eligible(result)
    assert result["amount"] == 0
    assert "not found" in result["message"].lower()


def test_edge_check_refund_changes_nothing(store: Store) -> None:
    first = store.check_refund("QB-1003", "E-401", "damaged")
    second = store.check_refund("QB-1003", "E-401", "damaged")
    assert first == second
    assert store.list_refunds() == []


def test_edge_note_without_personal_data_unchanged(store: Store) -> None:
    assert store.get_order("QB-1003")["note"] == "Leave the parcel with the guard at the gate."


def test_edge_empty_order_id_ticket_has_no_order(store: Store) -> None:
    assert store.create_ticket("General question", "other", "low", order_id="")["ok"] is True
    assert store.list_tickets()[0]["order_id"] is None


def test_edge_list_is_a_copy(store: Store) -> None:
    store.create_ticket("First", "other", "low")
    store.list_tickets().clear()
    assert len(store.list_tickets()) == 1
