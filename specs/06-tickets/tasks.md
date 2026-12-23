# Tasks: Tickets, handover, triage, and staff desk

- Plan: specs/06-tickets/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (X2 to X4, T1 to T13): Write all 18 offline tests from the test plan (red) | Files: tests/test_tickets.py | Done when: `tests/test_tickets.py` runs and fails because triage, `Store(db_path=...)`, and full `TicketDesk` methods do not exist yet
- [x] 2 (X4, T6, R19 to R23): Implement `copilot/triage.py` (`TicketTriage`, `apply_priority_rules`, `triage_message`) | Files: copilot/triage.py | Done when: `test_T6a` passes
- [x] 3 (X3, R13): Add optional `db_path=None` SQLite persistence (`store_refunds`, `store_tickets`) to `Store` | Files: copilot/store.py | Done when: `test_X3a` and all Phase 1 `tests/test_store.py` tests pass
- [x] 4 (T1 to T7, T10, T11): Expand `copilot/tickets.py` with `language`/`needs_human` columns, `open_tickets`, `set_status`, `reply`, `add_note`, `approve_refund_ticket`, `reject_refund_ticket` | Files: copilot/tickets.py | Done when: `test_T1a` through `test_T7a`, `test_T10a`, and `TicketDesk` checks pass
- [x] 5 (X2, X4, T6, T8, T9, T12, T13): Wire `triage_message` (with safe fallback) and `T12` log events (`refund_paid`, `refund_ticket`, `ticket_created`, `ticket_updated`, `escalated`) into `copilot/customer_agent.py` and `copilot/api.py` | Files: copilot/customer_agent.py, copilot/api.py | Done when: `test_X2a`, `test_X4a`, `test_T8a`–`test_T8c`, `test_T9a`, `test_T12a`, `test_T13a` pass
- [x] 6 (T11, T12): Add `staff` subcommands (`tickets`, `ticket`, `reply`, `status`, `approve`, `reject`) to `copilot/cli.py` and verify by hand with Part 5 "Try it" checklist | Files: copilot/cli.py | Done when: all 18 tests in `tests/test_tickets.py` pass and Part 5 "Try it" scenarios match
- [x] Last: run full `pytest`, verify Phase 1 + Phase 2 tests pass, set `specs/06-tickets/spec.md` Status to `Done`, commit | Done when: all tests are green and spec, plan, tasks, and code match
