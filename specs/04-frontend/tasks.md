# Tasks: Web Frontend and API

- Plan: specs/04-frontend/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (Setup): Ask user permission and add `fastapi`, `uvicorn` (and `httpx` in dev) | Files: `pyproject.toml`, `uv.lock` | Done when: `uv sync` succeeds
- [x] 2 (F1 to F8): Write all API tests from the test plan (red) | Files: `tests/test_api.py` | Done when: `uv run pytest tests/test_api.py` runs and fails because `copilot/api.py` does not exist yet
- [x] 3 (F1 to F7): Implement FastAPI backend `create_app` and endpoints | Files: `copilot/api.py` | Done when: all tests in `tests/test_api.py` pass
- [x] 4 (F4, F5, F8): Build the three-part staff console, approval modal, and Dashboard | Files: `frontend/index.html`, `frontend/styles.css`, `frontend/app.js` | Done when: all UI elements, accessibility features, light/dark mode, and API wiring are in place and `test_F8a_root_serves_frontend_html` passes
- [ ] 5 (F8): Add run instructions to `README.md` and verify in browser with the real model (5-message chat, refund approve, refund reject, jailbreak blocked) | Files: `README.md` | Done when: manual browser flow succeeds
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
