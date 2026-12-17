# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R1 to R18): Write all tests from the test plan | Files: tests/test_store.py | Done when: the tests run and fail (the code does not exist yet)
- [ ] 2 (R5): Build mask_pii | Files: copilot/safety.py | Done when: the R5 tests pass
- [ ] 3 (R1 to R4, R18): Build normalize_order_id, mask_phone, Store loading and get_order | Files: copilot/store.py | Done when: the R1 to R4 tests pass
- [ ] 4 (R6): Build find_products | Files: copilot/store.py | Done when: the R6 tests pass
- [ ] 5 (R7 to R13): Build check_refund | Files: copilot/store.py | Done when: the R7 to R13 tests pass
- [ ] 6 (R14): Build issue_refund and list_refunds | Files: copilot/store.py | Done when: the R14 tests pass
- [ ] 7 (R15 to R18): Build create_ticket and list_tickets | Files: copilot/store.py | Done when: the R15 to R18 tests pass
- [ ] 8: Write the try-by-hand script and compare with the assignment's expected results | Files: scripts/try_store.py | Done when: all 6 results match
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
