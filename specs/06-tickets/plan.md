# Plan: Tickets, handover, triage, and staff desk

- Spec: specs/06-tickets/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Expand `copilot/tickets.py` with full SQLite ticket lifecycle (`open_tickets`, `set_status`, `reply`, `add_note`, `approve_refund_ticket`, `reject_refund_ticket`, plus `language` and `needs_human` columns), add `copilot/triage.py` (`TicketTriage`, `apply_priority_rules`, `triage_message`) for mandatory X4/T6 structured triage with safe fallback on failure, add optional `db_path=None` SQLite persistence to `copilot/store.py` (`store_refunds` and `store_tickets` tables so `R13` holds across restarts without touching Phase 1 behavior when `db_path` is omitted), wire `T12` log events (`refund_paid`, `refund_ticket`, `ticket_created`, `ticket_updated`, `escalated`) and triage into `copilot/customer_agent.py` & `copilot/api.py`, and add the `staff` terminal commands to `copilot/cli.py`. Tests come first in `tests/test_tickets.py`, using `TicketDesk(":memory:")`, `Store(..., db_path=...)`, and `FakeChatModel(structured_responses=...)`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/triage.py` | new | `TicketTriage` Pydantic schema, `apply_priority_rules` (R20–R23), `triage_message` (R19, X4) |
| `copilot/store.py` | changed | Optional `db_path=None` SQLite persistence (`store_refunds`, `store_tickets`) so refunds and Phase 1 tickets survive restarts (X3, R13) |
| `copilot/tickets.py` | changed | Full `TicketDesk` (`open_tickets`, `set_status`, `reply`, `add_note`, `language`, `needs_human`), `approve_refund_ticket`, `reject_refund_ticket`, and `T12` logging support (T1–T11, T12) |
| `copilot/customer_agent.py` | changed | Triage every new ticket (`X4`/`T6`, fallback to defaults on error), log `refund_paid` and `refund_ticket` (`T12`), enforce `T8` and `T13` |
| `copilot/api.py` | changed | Triage pre-agent handover tickets (`X4`/`T6`) using the configured model, fallback cleanly if triage fails |
| `copilot/cli.py` | changed | Add `staff` subcommands (`tickets`, `ticket`, `reply`, `status`, `approve`, `reject`) with `T11` output & `T12` `ticket_updated`/`refund_paid` logging |
| `tests/test_tickets.py` | new | 18 offline unit/CLI tests covering X2–X4 and T1–T13 |

## 3. Data
`Store` SQLite tables (when `db_path` is provided):
- `store_refunds (id, refund_id, order_id, sku, reason, amount)`
- `store_tickets (id, ticket_id, summary, category, priority, order_id)`

`TicketDesk` SQLite table (`tickets`):
```python
{
    "ticket_id": "T-0001",
    "customer_id": "C-103",
    "order_id": "QB-1003",
    "category": "refund",
    "priority": "high",
    "status": "open",
    "reason": "refund_review",
    "summary": "Refund review for QB-1003 (E-401, Rs 6500)",
    "chat_summary": "My kettle is not working",
    "language": "english",
    "needs_human": True,
    "created_at": "2026-12-21T10:00:00",
    "updated_at": "2026-12-21T10:00:00",
    "staff_reply": "",
    "internal_note": "",
    "refund_sku": "E-401",
    "refund_amount": 6500,
}
```
`desk.for_customer(customer_id)` returns ONLY `{"ticket_id", "status", "summary", "order_id", "staff_reply"}` (`T10`).

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `Store(data_dir="data", today=None, db_path=None)` | optional `db_path` | loads existing `store_refunds`/`store_tickets` on init and inserts on `issue_refund`/`create_ticket`; `None` behaves identically to Phase 1 | X3, R13 |
| `TicketTriage` (`copilot/triage.py`) | Pydantic fields `category`, `priority`, `language`, `order_id`, `summary`, `needs_human` | validated structured triage object | R19, X4 |
| `apply_priority_rules(triage, text)` | `TicketTriage`, message text | new `TicketTriage` enforcing R20 (`order_id` fallback), R21 (`safety` -> `urgent` + `needs_human=True`), R22 (`legal` -> at least `high` + `needs_human=True`), R23 (`summary[:120]`) | R20–R23 |
| `triage_message(text, model)` | message text, chat model | calls `model.with_structured_output(TicketTriage)` once, then `apply_priority_rules` | R19–R23, X4 |
| `TicketDesk.create(..., language="english", needs_human=False)` | ticket args | `{"ok", "ticket_id", "status", "existing"}`; keeps higher priority of `REASONS[reason]` and `priority`; migrates older DB schema cleanly if `language`/`needs_human` columns missing | T1, T2, T6, T7 |
| `TicketDesk.open_tickets()` | none | non-`resolved`/`closed` tickets ordered by `urgent` → `high` → `normal` → `low`, then oldest `id ASC` | T11 |
| `TicketDesk.set_status(ticket_id, status)` | ID, target status | `{"ok": True}` or `{"ok": False, "error"}` enforcing `MOVES` | T3 |
| `TicketDesk.reply(ticket_id, text)` | ID, reply text | saves `staff_reply`, sets status `waiting_on_customer`, updates `updated_at` (refused if closed) | T11 |
| `TicketDesk.add_note(ticket_id, text)` | ID, note text | appends to `internal_note`, updates `updated_at` | T7, T11 |
| `approve_refund_ticket(desk, store, ticket_id, log_path=None)` | desk, store, ID | checks ticket has refund info and isn't resolved/closed, runs `store.issue_refund(...)`; if ok resolves ticket (`status="resolved"`) and returns `{"ok": True, "refund_id", "amount"}`; else pays nothing and returns `{"ok": False, "error"}` | T11, R14, X3 |
| `reject_refund_ticket(desk, ticket_id, reason, log_path=None)` | desk, ID, reason | saves staff reply with reason, marks ticket `resolved`, returns `{"ok": True}` or `{"ok": False, "error"}` | T11 |
| `cli.main` (`staff` subcommands) | `tickets`, `ticket <id>`, `reply <id> <text>`, `status <id> <status>`, `approve <id>`, `reject <id> <reason>` | prints human-readable desk views and logs `ticket_updated` / `refund_paid` (`T12`) | T11, T12 |

## 5. Screens
Staff terminal commands (`uv run python -m copilot.cli staff ...`):
- `staff tickets` — table of open tickets, urgent first then oldest first
- `staff ticket T-0001` — full ticket details including `language`, `needs_human`, `refund_sku`/`refund_amount`, `internal_note`, `staff_reply`
- `staff reply T-0001 "..."` — records reply and sets `waiting_on_customer`
- `staff status T-0001 resolved` — applies `T3` status move
- `staff approve T-0001` / `staff reject T-0001 "reason"` — approves (re-checking `R14`) or rejects refund ticket

## 6. Test plan
All 18 tests live in `tests/test_tickets.py`, using offline fakes (`FakeChatModel`, `TicketDesk(":memory:")`, `tmp_path` SQLite files/logs).

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_X2a_small_refund_paid_immediately_while_staff_G8_unchanged` | X2-a | `tests/test_tickets.py` |
| `test_X3a_store_and_desk_persist_refunds_and_tickets_across_restarts` | X3-a | `tests/test_tickets.py` |
| `test_X4a_new_ticket_triaged_and_falls_back_cleanly_on_error` | X4-a | `tests/test_tickets.py` |
| `test_T1a_ticket_desk_persists_tickets_in_sqlite_file` | T1-a | `tests/test_tickets.py` |
| `test_T2a_ticket_stores_all_fields_masks_pii_and_truncates_summary` | T2-a | `tests/test_tickets.py` |
| `test_T3a_status_transitions_allow_valid_and_refuse_invalid_moves` | T3-a | `tests/test_tickets.py` |
| `test_T4a_detect_handover_checks_safety_legal_then_human` | T4-a | `tests/test_tickets.py` |
| `test_T5a_human_phrases_match_case_and_extra_spaces` | T5-a | `tests/test_tickets.py` |
| `test_T6a_triage_keeps_higher_priority_and_applies_R20_to_R23` | T6-a | `tests/test_tickets.py` |
| `test_T7a_duplicate_open_issue_appends_note_and_reuses_ticket_id` | T7-a | `tests/test_tickets.py` |
| `test_T8a_refund_at_1000_is_paid_immediately` | T8-a | `tests/test_tickets.py` |
| `test_T8b_refund_over_1000_creates_high_refund_review_ticket` | T8-b | `tests/test_tickets.py` |
| `test_T8c_ineligible_refund_is_refused_without_ticket_or_refund` | T8-c | `tests/test_tickets.py` |
| `test_T9a_ticket_reply_includes_id_status_and_24h_message` | T9-a | `tests/test_tickets.py` |
| `test_T10a_for_customer_hides_internal_notes_and_other_customers` | T10-a | `tests/test_tickets.py` |
| `test_T11a_staff_desk_orders_urgent_first_replies_approves_and_rejects` | T11-a | `tests/test_tickets.py` |
| `test_T12a_logs_all_five_ticket_and_refund_events_with_customer_id` | T12-a | `tests/test_tickets.py` |
| `test_T13a_customer_has_no_approve_or_status_change_tool_or_endpoint` | T13-a | `tests/test_tickets.py` |

## 7. Risks
- **Shared SQLite file locking (`Store` + `TicketDesk` on `db/quickbasket.db`):** Both use `sqlite3.connect(db_path, check_same_thread=False)` with short per-operation transactions and separate table names (`store_refunds`/`store_tickets` vs `tickets`), preventing schema conflicts and thread errors.
- **Triage failure losing a ticket (`X4`):** If `triage_message` throws (timeout, network error, invalid structured output), callers catch `Exception` cleanly and create the ticket with `REASONS[reason]` defaults so no escalation or refund review is ever lost.
- **Double refund via ticket approval after direct small refund or expired window (`T11`, `R14`):** `approve_refund_ticket` always delegates to `store.issue_refund`, which re-checks `R7`–`R13` (including `R13` persisted in SQLite) before paying and resolving the ticket.
