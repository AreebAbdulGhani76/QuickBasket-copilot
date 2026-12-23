# Tasks: Customer web chat

- Plan: specs/07-web-chat/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (W1 to W8): Write all 8 offline tests from the test plan (red) | Files: tests/test_web_chat.py | Done when: `tests/test_web_chat.py` runs and fails because `web/` and FastAPI `/` static serving do not exist yet
- [ ] 2 (W1, W8): Serve `web/index.html` at `GET /` and static assets at `/web` from `copilot/api.py`, plus create initial `web/index.html` shell | Files: copilot/api.py, web/index.html | Done when: `GET /` returns 200 HTML, `test_W1a` and `test_W8a` static/route checks pass, and existing `tests/test_customer_agent.py` + `tests/test_tickets.py` remain green
- [ ] 3 (W1 to W8): Build responsive mobile-friendly markup and styling in `web/index.html` and `web/styles.css` (login card, chat screen, typing note, sources, ticket badge, My tickets panel, phone layout) | Files: web/index.html, web/styles.css | Done when: `test_W2a` and `test_W8a` pass and layout fits a 375 px phone screen cleanly
- [ ] 4 (W1 to W8): Implement `web/app.js` for login/logout, chat with `typing…` + disabled Send, per-turn sources, ticket badge, `"My tickets"` view, `"Talk to a person"`, `"New chat"`, `401`/`429`/error handling, and safe DOM rendering | Files: web/app.js | Done when: all 8 tests in `tests/test_web_chat.py` pass
- [ ] 5 (W1 to W8): Start the backend locally (`uv run uvicorn copilot.api:create_app --factory`) and verify login, chat, `"typing…"`, sources, ticket badge, `"My tickets"`, `"Talk to a person"`, `"New chat"`, `"Log out"`, and phone viewport in a browser | Files: (manual / browser check) | Done when: all W1–W8 behaviors work end-to-end on desktop and 375 px mobile viewport
- [ ] Last: run full `uv run pytest`, set `specs/07-web-chat/spec.md` Status to `Done`, commit | Done when: all tests are green and spec, plan, tasks, and code match
