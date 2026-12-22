# Tasks: Customer agent and backend

- Plan: specs/05-customer-agent/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (A1 to A12): Write all offline unit and API tests from the test plan (red) | Files: tests/test_customer_agent.py | Done when: `tests/test_customer_agent.py` runs and fails because `copilot/customer_agent.py` and `copilot/api.py` do not exist yet
- [x] 2 (A4, A8, A9, A12): Add minimal `copilot/tickets.py` (`REASONS`, `detect_handover`, `TicketDesk`) and customer-ID + Pinecone-key logging support in `copilot/logs.py` and `copilot/guardrails.py` | Files: copilot/tickets.py, copilot/logs.py, copilot/guardrails.py | Done when: `TicketDesk(":memory:")`, `detect_handover`, and customer-scoped logging work while all Phase 1 tests remain green
- [x] 3 (A1, A3, A4, A5, A6, A7, A9, A11): Implement `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, `build_customer_agent`, and `chat_once` | Files: copilot/customer_agent.py | Done when: `test_A3a`, `test_A4a`, `test_A5a`, `test_A6a`, `test_A7a`, `test_A9a`, `test_A11a`, and middleware-order tests pass
- [x] 4 (A1, A2, A8, A9, A10, A11, A12): Implement FastAPI backend `create_app` with `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets`, session tokens, CORS, and pre-agent handover | Files: copilot/api.py | Done when: all 14 tests in `tests/test_customer_agent.py` pass
- [ ] 5: Try it by hand on `http://localhost:8000/docs` (Part 5 checklist: C-105 login, QB-1005, card payment source, QB-1003 unknown, C-103 impersonation rejected, wrong digits & 401) | Files: (manual check) | Done when: all 6 live `/docs` checks match Part 5
- [ ] Last: run full `pytest`, verify Phase 1 + Phase 2 tests pass, set `specs/05-customer-agent/spec.md` Status to `Done`, commit | Done when: all tests are green and spec, plan, tasks, and code match
