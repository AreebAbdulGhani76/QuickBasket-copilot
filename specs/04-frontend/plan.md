# Plan: Web Frontend and API

- Spec: specs/04-frontend/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build a clean FastAPI backend in `copilot/api.py` using a factory function `create_app(model=None, store=None, log_path=DEFAULT_LOG_PATH)` that stores `store`, `agent`, `log_path`, and per-chat metadata in `app.state` (no module-level globals holding data). Reuse `build_agent`, `Store`, and the streaming/interrupt/approval helpers from `copilot/cli.py` so all guardrails (G1–G10), PII masking (R5/G7), and JSONL logging (L1–L8) behave identically to the terminal chat. Serve plain HTML, CSS, and JavaScript from `frontend/` via FastAPI `StaticFiles` with no build step.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `pyproject.toml` | changed | Add `fastapi`, `uvicorn` to dependencies and `httpx` to dev dependencies |
| `copilot/api.py` | new | FastAPI app factory `create_app`, Pydantic request/response models, `/api/chats`, `/api/chats/{id}/messages`, `/api/chats/{id}/approval`, `/api/summary`, `/api/logs`, static file serving |
| `tests/test_api.py` | new | FastAPI `TestClient` tests using `tests/fakes.py` for F1-a through F8-a |
| `frontend/index.html` | new | Semantic 3-pane staff console, Dashboard view, and accessible refund approval modal |
| `frontend/styles.css` | new | 8px grid, neutral greys + fresh green, light/dark mode, responsive tabs, AA contrast, reduced motion |
| `frontend/app.js` | new | Fetch client, chat list, `textContent` rendering (`dir="auto"`), tool step spinner/tick, order/ticket card, guardrail badge, modal focus trap + Esc, Dashboard polling |
| `README.md` | changed | Add short "How to run the web console" section with `uv run uvicorn` command |

## 3. Data
Per-chat metadata in `app.state.chats[thread_id]`:
```json
{
  "thread_id": "3f2a...",
  "title": "New chat",
  "created_at": "2026-12-18T17:05:00",
  "context": {"order": null, "ticket": null}
}
```
Pending approval payload returned by `POST /api/chats/{id}/messages`:
```json
{
  "status": "approval_required",
  "thread_id": "3f2a...",
  "tool_steps": [{"id": "call_1", "name": "check_refund", "status": "done"}, {"id": "call_2", "name": "issue_refund", "status": "waiting"}],
  "pending_approval": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged", "amount": 520, "eligible": true, "message": "Eligible for refund of Rs 520."},
  "guardrail": {"status": "normal", "blocked_count": 0, "flagged": false, "ticket_id": null},
  "context": {"order": {...}, "ticket": null}
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `create_app(model=None, store=None, log_path=DEFAULT_LOG_PATH)` | optional model, store, log_path | configured `FastAPI` instance with `app.state` | F1, F6 |
| `create_chat()` (`POST /api/chats`) | none | `{"thread_id", "title", "created_at"}` | F1 |
| `send_message(chat_id, body)` (`POST /api/chats/{id}/messages`) | `{"message": str}` | `tool_steps`, `status` (`completed` / `approval_required` / `error`), `reply` or `pending_approval`, `guardrail`, `context` | F2, F3, F4, F6, F7 |
| `submit_approval(chat_id, body)` (`POST /api/chats/{id}/approval`) | `{"decision": "approve"\|"reject", "reason": str}` | `status`, `decision`, `reason`, `reply`, `tool_steps`, `guardrail`, `context` | F3, F6, F7 |
| `get_summary()` (`GET /api/summary`) | none | `summarize_logs(log_path)` dict | F5 |
| `get_logs(last=20)` (`GET /api/logs?last=N`) | `last: int` (1–200) | `{"lines": [...]}` masked log entries | F5, F6 |

## 5. Screens
1. **Chat Console (default tab):**
   - Left sidebar: "QuickBasket Support" logo, "New chat" button, session chat list (title + time).
   - Centre: chat header, `aria-live` message list (customer right / copilot left, timestamps, `dir="auto"`, plain text), "Waiting for staff approval" banner when paused, quick-start chips (`Order status`, `Refund`, `Product search`, `Complaint`), textarea (Enter sends, Shift+Enter newline) + 1,000-char counter + Send button.
   - Right panel: "Live activity" tool steps (spinner -> tick), Order/Ticket summary card, Guardrail status badge (`Normal` / `Blocked messages: N/3 strikes` / `Chat flagged, ticket T-XXXX`).
   - Refund Modal: Order ID, Item SKU, Reason, Amount in Rs, Approve & Reject buttons (Reject requires reason; Esc closes; focus trapped).
2. **Dashboard tab:**
   - 8 metric cards (`messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`).
   - Table of last 20 log lines with `INFO`, `WARNING`, `ERROR` badges.
3. **Mobile / Tablet:** Top view tabs switch between Chats, Chat, Activity, and Dashboard.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_F1a_create_chats_isolated` | F1-a | `tests/test_api.py` |
| `test_F2a_send_message_tool_steps_and_reply` | F2-a | `tests/test_api.py` |
| `test_F2b_jailbreak_blocked_without_model_call` | F2-b | `tests/test_api.py` |
| `test_F2c_empty_and_too_long_blocked` | F2-c | `tests/test_api.py` |
| `test_F2d_three_strikes_flags_chat` | F2-d | `tests/test_api.py` |
| `test_F2e_canary_leak_blocked` | F2-e | `tests/test_api.py` |
| `test_F3a_refund_pauses_for_approval` | F3-a | `tests/test_api.py` |
| `test_F3b_approve_refund_issues_and_logs` | F3-b | `tests/test_api.py` |
| `test_F3c_reject_refund_skips_payment_and_logs` | F3-c | `tests/test_api.py` |
| `test_F3d_reject_requires_reason` | F3-d | `tests/test_api.py` |
| `test_F4a_context_card_returns_order_and_ticket` | F4-a | `tests/test_api.py` |
| `test_F5a_summary_returns_l7_counts` | F5-a | `tests/test_api.py` |
| `test_F5b_logs_returns_last_20_masked` | F5-b | `tests/test_api.py` |
| `test_F6a_no_pii_or_secrets_in_responses` | F6-a | `tests/test_api.py` |
| `test_F7a_model_error_returns_polite_reply` | F7-a | `tests/test_api.py` |
| `test_F8a_root_serves_frontend_html` | F8-a | `tests/test_api.py` |

## 7. Risks
- **Model/key leaked at import time:** If `copilot/api.py` calls `get_model()` at module import, tests without `.env` will fail. Mitigation: lazy-import and call `get_model()` only inside `create_app()` when `model is None`.
- **XSS from customer or tool text:** Mitigation: use `textContent` everywhere in `frontend/app.js`, never `innerHTML` for message or log content.
- **Unmasked PII in tool args or error strings:** Mitigation: pass all returned log lines and context strings through `mask_pii` / `_clean`.
