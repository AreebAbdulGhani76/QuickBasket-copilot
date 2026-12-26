# Plan: Customer web chat

- Spec: specs/07-web-chat/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build a clean, responsive plain HTML/CSS/JavaScript web chat application in `web/` (`index.html`, `styles.css`, `app.js`) and serve it directly from FastAPI (`copilot/api.py`) at `/` and `/web/*`. Serving `web/` from FastAPI keeps the app zero-build, same-origin (no extra CORS friction at `http://localhost:8000/`), and free of any API keys or secrets. All UI rendering uses safe DOM text nodes (`textContent`) to prevent HTML/XSS injection, stores session state in memory/`sessionStorage`, talks strictly to `/api/login`, `/api/logout`, `/api/chat`, and `/api/tickets`, and uses mobile-first CSS with `@media (max-width: 600px)` for 375 px phone screens.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/api.py` | changed | Mount `web/` static files at `/web` and serve `web/index.html` at `GET /` (without affecting `/api/*` routes or `test_T13a` route-name checks) |
| `web/index.html` | new | Semantic single-page structure: Login view (`W1`), Chat view (`W2`–`W4`, `W6`, `W7`), and My tickets panel (`W5`), with mobile viewport meta tag (`W8`) |
| `web/styles.css` | new | QuickBasket visual styling, typing indicator styling, source chips, ticket badges, and responsive phone-screen layout (`W2`–`W8`) |
| `web/app.js` | new | Client state, `fetch` calls to `/api/*` only, safe DOM rendering, typing/disabled state, `"Talk to a person"`, `"New chat"`, `"Log out"`, `"My tickets"`, and `401`/`429`/error handling (`W1`–`W8`) |
| `tests/test_web_chat.py` | new | Offline tests covering W1 to W8 using FastAPI `TestClient`, static HTML/CSS/JS contract checks, and end-to-end backend chat/ticket/logout flows |

## 3. Data
Browser client state (held in memory and optionally mirrored to `sessionStorage`, cleared on `"Log out"` or `401`):
```javascript
{
  token: "<bearer-token-from-api-login>",
  customerId: "C-101",
  customerName: "Ayesha Siddiqui",
  chatId: "chat-<unique-id>",
  view: "chat", // "chat" | "tickets"
  isSending: false,
  messages: [
    {
      role: "assistant",
      text: "Debit and credit cards are accepted at your door. (From: Payment methods)",
      sources: ["Payment methods › Card on delivery"],
      ticket: { ticket_id: "T-0001", status: "open" }
    }
  ]
}
```
All data sent to and received from the backend uses the existing `/api/login`, `/api/logout`, `/api/chat`, and `/api/tickets` JSON contracts defined in `TECH-REQUIREMENTS-PHASE-2.md` section 4.

## 4. Functions
| Function / Route | Input | Output | Rules |
|---|---|---|---|
| `GET /` (`copilot/api.py`) | HTTP GET | Serves `web/index.html` (`text/html`) | W1, W8 |
| `/web` static mount (`copilot/api.py`) | HTTP GET `/web/styles.css`, `/web/app.js` | Serves static assets from `web/` | W8 |
| `apiFetch(path, options)` (`web/app.js`) | relative `/api/...` path + fetch options | JSON response; clears session & returns to login on `401`; surfaces clear `detail` on `401`/`429`/`5xx` | W1, W8 |
| `handleLogin(event)` (`web/app.js`) | `customer_id`, `last4` form values | Calls `POST /api/login`, stores session, creates fresh `chatId`, switches to Chat view, or displays `#login-error` | W1 |
| `setTyping(active)` (`web/app.js`) | boolean | Toggles `#typing-indicator` visibility and disables/enables `#send-btn`, `#talk-human-btn`, and `#message-input` | W2 |
| `appendMessage(msg)` (`web/app.js`) | `{role, text, sources?, ticket?}` | Safely appends message bubble (`textContent`), optional `.message-sources` list (`W3`), and optional `.ticket-badge` (`W4`) | W2, W3, W4 |
| `sendChatMessage(text)` (`web/app.js`) | non-empty message string | Shows user bubble, enables `setTyping(true)`, posts to `/api/chat` with `chat_id`, renders reply + sources + ticket, disables typing in `finally` | W2, W3, W4 |
| `handleTalkToPerson()` (`web/app.js`) | click event | Calls `sendChatMessage("Talk to a person")` so `detect_handover` creates `asked_for_human` ticket and shows reply + ticket badge | W6 |
| `openMyTickets()` (`web/app.js`) | click event | Calls `GET /api/tickets`, renders `#tickets-list` with `ticket_id`, `status`, `summary`, `order_id`, and `staff_reply`, switches to Tickets view | W5 |
| `startNewChat()` (`web/app.js`) | click event | Generates a fresh `chatId`, clears `messages` and `#chat-messages`, switches back to Chat view | W7 |
| `handleLogout()` (`web/app.js`) | click event | Calls `POST /api/logout`, clears session state + `sessionStorage`, clears chat/ticket DOM, returns to Login view | W7 |

## 5. Screens
1. **Login screen (`#login-view`):**
   - QuickBasket header & subtitle.
   - Inputs: `Customer ID` (placeholder `C-101`) and `Last 4 phone digits` (placeholder `4567`, max length 4, numeric input mode).
   - `Sign in` submit button and inline `#login-error` banner.
2. **Chat screen (`#chat-view`):**
   - Top bar: customer name/ID, `"My tickets"` button, `"New chat"` button, `"Log out"` button.
   - Scrollable conversation area (`#chat-messages`): user bubbles and assistant bubbles, each assistant bubble optionally showing `"Sources:"` (`W3`) and a `"Ticket T-XXXX · open"` badge (`W4`).
   - `"typing…"` indicator (`#typing-indicator`, hidden when idle, visible while waiting).
   - Composer bar: `"Talk to a person"` quick-handover button (`W6`), message input (`#message-input`), and `"Send"` button (`#send-btn`).
3. **My tickets screen/panel (`#tickets-view`):**
   - Header with `"Back to chat"` and `"Refresh"` buttons.
   - Ticket cards showing `ticket_id`, `status` badge, `summary`, `order_id` (when present), and `staff_reply` (or `"Waiting for staff reply"`), with an empty state when no tickets exist.
4. **Mobile phone layout (`<= 600px`):**
   - Full-height single-column layout (`100dvh`), wrapped compact header buttons, readable `16px` input font size (prevents mobile zoom), zero horizontal overflow (`overflow-x: hidden`).

## 6. Test plan
All tests live in `tests/test_web_chat.py`, running offline with FastAPI `TestClient`, `ScriptedChatModel`, `fake_embeddings()`, `memory_pinecone()`, and `TicketDesk(":memory:")`.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_W1a_serves_login_ui_and_returns_clear_error_or_session` | W1-a | `tests/test_web_chat.py` |
| `test_W2a_web_chat_has_composer_send_button_and_typing_indicator_hooks` | W2-a | `tests/test_web_chat.py` |
| `test_W3a_chat_renders_sources_per_answer_without_stale_leak` | W3-a | `tests/test_web_chat.py` |
| `test_W4a_chat_renders_ticket_number_and_status_when_created` | W4-a | `tests/test_web_chat.py` |
| `test_W5a_my_tickets_view_shows_own_tickets_and_staff_replies_only` | W5-a | `tests/test_web_chat.py` |
| `test_W6a_talk_to_person_button_triggers_asked_for_human_handover` | W6-a | `tests/test_web_chat.py` |
| `test_W7a_new_chat_and_logout_controls_and_backend_session_reset` | W7-a | `tests/test_web_chat.py` |
| `test_W8a_web_files_have_no_secrets_call_only_backend_and_support_phone_viewport` | W8-a | `tests/test_web_chat.py` |

## 7. Risks
- **Breaking `test_T13a` route check in `tests/test_tickets.py`:** `test_T13a` asserts no route path on `client.app.routes` contains `"approve"` or `"status"`. Using `/` and `/web` keeps all route paths compliant.
- **XSS from customer or staff text:** Using `innerHTML` with user messages, assistant replies, or staff replies could run injected scripts. We will build all dynamic text nodes strictly via `document.createElement` + `.textContent`.
- **Stale token or double-send race:** Clicking `"Talk to a person"` or `"Send"` twice while a turn is running could duplicate tickets or messages. Disabling inputs/buttons during `isSending` and clearing the session cleanly on `401` prevents both.
