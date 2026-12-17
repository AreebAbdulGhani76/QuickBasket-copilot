# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Plain Python, no AI and no model. `copilot/safety.py` holds `mask_pii` (R5) with one regular expression per kind of personal data. `copilot/store.py` holds `normalize_order_id` (R1) and the `Store` class, which loads `data/orders.json` and `data/products.json` once and keeps its own tickets and refunds in lists on the object (R18, no globals). `check_refund` holds every refund rule in one place; `issue_refund` calls it again before paying (R14). Tests come first, in `tests/test_store.py`, one per acceptance criterion.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | new | `mask_pii(text)` (R5) |
| copilot/store.py | new | `normalize_order_id(text)`, `Store` class (R1 to R18) |
| tests/test_store.py | new | one test per acceptance criterion |
| scripts/try_store.py | new | prints the 6 "Try it by hand" calls (not part of the copilot package) |

## 3. Data
Loaded from `data/` (read only):
```
order   = {"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui", "phone": "0300-1234567",
           "area": "Gulshan-e-Iqbal", "note": "", "status": "delivered",
           "placed_on": "2026-12-19", "delivered_on": "2026-12-20",
           "items": [{"sku": "F-102", "qty": 2, "price": 260}, ...],
           "delivery_fee": 150, "total": 3020}
product = {"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh", "price": 260, "in_stock": true}
```
Kept on each `Store` object (start empty):
```
refunds = [{"refund_id": "RF-0001", "order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520}]
tickets = [{"ticket_id": "T-0001", "summary": "Rider was rude", "category": "complaint", "priority": "normal", "order_id": None}]
```
`get_order` joins each item with its product to add `name`, `category` and `line_total`. Refund and ticket numbers come from the length of the list + 1, so a refused attempt never uses a number.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| mask_pii(text) | text | text with [EMAIL], [CARD], [CNIC], [PHONE] (in that order, so a card is not read as a phone) | R5 |
| normalize_order_id(text) | text | "QB-1001" or None; full match of optional "#", "qb", optional space or dash, 4 digits, any capitals, spaces around ignored | R1 |
| mask_phone(phone) (helper) | "0300-1234567" | "0300-*****67": first 4 digits, a dash, a star for each hidden digit, last 2 | R3 |
| Store(data_dir="data", today=None) | data folder, date text (None = store_today()) | a store with empty tickets and refunds | R18 |
| store.get_order(order_id) | ID in any form | dict (R2 keys, phone masked, note masked) or None | R1 to R4 |
| store.find_products(query) | text | up to 5 dicts: sku, name, category, price, in_stock | R6 |
| normalize_reason(reason) (helper) | "Wrong item" | "wrong_item" (lower case, spaces/dashes to `_`) | R9 |
| store.check_refund(order_id, sku, reason) | IDs, reason | {"eligible", "amount", "message"}; amount 0 when not eligible; checks in order: order exists, delivered (R7), SKU in order (R8), reason allowed (R9), reason fits category (R10), time limit (R11), not refunded yet (R13); amount = qty × price (R12) | R7 to R13 |
| store.issue_refund(order_id, sku, reason) | IDs, reason | {"ok": True, "refund_id", "amount"} or {"ok": False, "error"}; calls check_refund again first | R14 |
| store.create_ticket(summary, category, priority, order_id=None) | ticket fields | {"ok": True, "ticket_id"} or {"ok": False, "error"} | R15 to R17 |
| store.list_tickets() / store.list_refunds() | – | copies of the lists | R15, R14 |

Days since delivery = (store date − delivered_on) in whole days. Limit: 1 for fresh, 7 for the rest; refused when days > limit.

## 5. Screens
None in this feature (the chat comes in Feature 2). `scripts/try_store.py` prints the results of the 6 calls in the assignment.

## 6. Test plan
All in `tests/test_store.py`, using `Store(today="2026-12-21")`.

| Test name | Checks criterion |
|---|---|
| test_R1a_typed_forms_become_QB_1001 | R1-a |
| test_R1b_other_texts_are_not_order_ids | R1-b |
| test_R2a_get_order_returns_all_fields | R2-a |
| test_R2b_unknown_order_gives_none | R2-b |
| test_R3a_phone_is_masked | R3-a |
| test_R3b_full_phone_never_in_result | R3-b |
| test_R4a_note_of_QB_1018_hides_phone | R4-a |
| test_R4b_note_of_QB_1025_hides_email | R4-b |
| test_R5a_phone_with_dash | R5-a |
| test_R5b_other_phone_forms | R5-b |
| test_R5c_cnic | R5-c |
| test_R5d_email | R5-d |
| test_R5e_card_forms | R5-e |
| test_R5f_other_text_unchanged | R5-f |
| test_R6a_search_by_name_any_case | R6-a |
| test_R6b_search_by_sku_shows_out_of_stock | R6-b |
| test_R6c_at_most_5_results | R6-c |
| test_R6d_empty_or_unknown_search_finds_nothing | R6-d |
| test_R7a_out_for_delivery_not_eligible | R7-a |
| test_R7b_cancelled_not_eligible | R7-b |
| test_R8a_sku_not_in_order | R8-a |
| test_R8b_sku_any_case | R8-b |
| test_R9a_reason_spelling_forms_accepted | R9-a |
| test_R9b_unknown_reason_refused | R9-b |
| test_R10a_grocery_changed_mind_ok | R10-a |
| test_R10b_electronics_changed_mind_refused | R10-b |
| test_R10c_electronics_not_working_ok_expired_refused | R10-c |
| test_R10d_household_expired_refused | R10-d |
| test_R10e_fresh_not_working_refused | R10-e |
| test_R11a_day_7_is_fine | R11-a |
| test_R11b_day_8_is_too_late | R11-b |
| test_R11c_fresh_day_1_is_fine | R11-c |
| test_R11d_fresh_day_2_is_too_late | R11-d |
| test_R11e_day_0_is_fine | R11-e |
| test_R12a_delivery_fee_not_refunded | R12-a |
| test_R12b_amount_is_qty_times_price | R12-b |
| test_R13a_line_paid_only_once | R13-a |
| test_R13b_check_after_refund_not_eligible | R13-b |
| test_R14a_issue_refund_pays_and_records | R14-a |
| test_R14b_issue_refund_rechecks_rules | R14-b |
| test_R14c_refused_refund_uses_no_number | R14-c |
| test_R15a_ticket_created | R15-a |
| test_R15b_summary_1_and_200_chars_ok | R15-b |
| test_R15c_bad_summary_refused | R15-c |
| test_R15d_order_id_normalized | R15-d |
| test_R15e_unknown_order_refused | R15-e |
| test_R16a_bad_category_refused | R16-a |
| test_R16b_bad_priority_refused | R16-b |
| test_R17a_ticket_numbers_in_order | R17-a |
| test_R18a_stores_do_not_share | R18-a |
| test_edge_unknown_order_refund_refused | Edge case |
| test_edge_check_refund_changes_nothing | Edge case |

## 7. Risks
- Day counting off by one: tested at day 7/8, fresh day 1/2 and day 0.
- A regular expression that eats order IDs or prices: R5-f checks that normal text does not change.
- A card number read as a phone number: cards are masked before phones, and R5-e tests it.
- The data folder not found when tests run from another folder: a relative `data_dir` that does not exist is looked up next to the project root.
