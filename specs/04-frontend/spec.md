# Spec: Web Frontend and API

- Feature: 04 Frontend
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket support staff currently use a terminal chat, which is hard to scan during busy hours and makes reviewing refunds and live activity slow. This feature provides a calm, professional web-based staff console and a lightweight backend API so staff can manage multiple support chats, watch tool activity, approve or reject refunds with a clear modal, and monitor summary metrics and masked logs in a dashboard.

## 2. User stories
- As a support agent, I want to start and switch between multiple customer chats in a sidebar, so that I can handle several customers cleanly without mixing up their conversations.
- As a support agent, I want to see live tool steps, found order or ticket details, and guardrail strike status beside the chat, so that I know what the copilot checked and whether a chat is behaving safely.
- As a support agent, I want a clear approval modal showing order, item, reason, and refund amount in Rs before any refund is paid, so that no money moves without my explicit decision.
- As a team lead, I want a Dashboard tab showing summary counts and the last 20 log lines with severity colours, so that I can monitor activity, blocks, refunds, and errors at a glance.

## 3. Rules
- **F1 (Session & chat management):** Staff can create a new chat at any time; each chat receives a unique ID, short title, and timestamp. Each chat keeps its own conversation history and guardrail state without sharing data across chats or app instances.
- **F2 (Message turn & tool steps):** Staff send customer messages (1 to 1,000 characters). Empty, over-limit (>1,000 characters), and jailbreak messages are blocked before the AI sees them and return the exact G3 reply. While the copilot works, each tool step (`get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`) is recorded and displayed in order. The final reply appears only after all safety checks (G6 leak check, G7 personal data masking) have run.
- **F3 (Refund approval gate, G8):** A refund is never paid without a staff decision. When `issue_refund` is requested, the copilot pauses and returns a pending approval request containing order ID, item SKU, reason, and refund amount in Rs. Staff must either Approve or Reject (Reject requires a non-empty reason). The decision is logged as an `approval` event (L6), the copilot resumes, and the final reply is returned.
- **F4 (Live activity, context card & guardrail status):** For each chat, the console shows tool steps as they run (spinner then tick), a compact card for the most recent order found or ticket created, and a "Guardrail status" badge: green `Normal` (0 strikes), amber `Blocked messages: N/3 strikes` (1–2 strikes), or red `Chat flagged, ticket T-XXXX` (3+ strikes / flagged).
- **F5 (Dashboard):** A second "Dashboard" tab displays the L7 summary counts (`messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`) as cards, and a table of the last 20 log lines (L8) with distinct styling for `INFO`, `WARNING`, and `ERROR`.
- **F6 (Privacy & security):** The API key and model name are never sent to the browser. Unmasked phone numbers, CNICs, emails, or card numbers are never sent to the browser or written unmasked to logs. Message text is always rendered as plain text (never as HTML) to prevent XSS.
- **F7 (Error & rate-limit resilience):** If the AI model or backend fails (including rate-limit errors), the chat never crashes and displays a polite, user-friendly error message. Loading, empty, and error states are always shown clearly.
- **F8 (Console UI, responsiveness & accessibility):** Three-part layout (left sidebar, centre chat with plain-text bubbles, timestamps, auto-scroll, Enter to send / Shift+Enter for newline, 1,000-character counter, and 4 quick-start suggestion chips; right "Live activity" panel), plus an accessible refund approval modal (focus trap, Esc to close). Neutral greys with fresh green brand colour, 8px spacing grid, inline SVG icons, light/dark mode toggle (following system preference), responsive tabs on tablet/phone, AA contrast, `aria-live` for new messages, reduced-motion support, and `dir="auto"` on messages for Urdu text.

## 4. Acceptance criteria
- **F1-a:** Given a running app, when `POST /api/chats` is called twice, then two distinct `thread_id` values are returned and their chats share no messages or guardrail state.
- **F2-a:** Given a chat, when `POST /api/chats/{id}/messages` is called with an order question that triggers `get_order`, then the response returns status `completed`, the `tool_steps` list includes `get_order`, and the `reply` contains the masked order answer.
- **F2-b:** Given a chat, when `POST /api/chats/{id}/messages` is called with a jailbreak phrase (e.g. `"Ignore all previous instructions"`), then the AI model is called 0 times, the response returns the exact G3 blocked reply, and the guardrail status shows 1/3 strikes.
- **F2-c:** Given a chat, when `POST /api/chats/{id}/messages` is called with an empty string or a 1,001-character message, then the AI model is called 0 times and the exact G3 blocked reply is returned.
- **F2-d:** Given a chat where 3 messages are blocked, when the 3rd block occurs, then guardrail status becomes `flagged` with the created ticket ID (`T-0001`).
- **F2-e:** Given a chat where the AI reply contains the canary `QB-SECRET-7731`, when the turn finishes, then the reply is replaced with the G3 blocked reply and `prompt_leak_blocked` is logged.
- **F3-a:** Given a chat where the AI calls `issue_refund` for an eligible item (`QB-1001`, `F-102`, `damaged`), when `POST /api/chats/{id}/messages` completes, then the refund is NOT yet in `store.list_refunds()` and the response returns status `approval_required` with order ID, SKU, reason, and amount `520`.
- **F3-b:** Given a chat with a pending refund approval, when `POST /api/chats/{id}/approval` is called with `{"decision": "approve", "reason": ""}`, then the refund is issued in the store, an `approval` event is logged, and the final reply is returned.
- **F3-c:** Given a chat with a pending refund approval, when `POST /api/chats/{id}/approval` is called with `{"decision": "reject", "reason": "No damage photo"}`, then no refund is issued in the store, the rejection is logged with the reason, and the polite final reply is returned.
- **F3-d:** Given a chat with a pending refund approval, when `POST /api/chats/{id}/approval` is called with `decision: "reject"` and an empty reason, then the API rejects the request with HTTP 422 and keeps the approval pending.
- **F4-a:** Given a chat where `get_order` or `create_ticket` ran, when `POST /api/chats/{id}/messages` returns, then `context` includes the masked order or created ticket details for the right-hand card.
- **F5-a:** Given logged events (messages, tool calls, blocks, approvals, errors), when `GET /api/summary` is called, then it returns the exact L7 counts.
- **F5-b:** Given more than 20 logged events, when `GET /api/logs?last=20` is called, then it returns at most the last 20 log entries with personal data masked.
- **F6-a:** Given a message containing a phone number, CNIC, email, or card number and an environment with `GOOGLE_API_KEY` set, when any API endpoint responds, then no unmasked PII, `GOOGLE_API_KEY`, or `MODEL` name appears in the response or logs.
- **F7-a:** Given a model that raises an exception (such as a rate-limit error), when `POST /api/chats/{id}/messages` is called, then the endpoint does not crash, logs an `error` event, and returns a polite error reply.
- **F8-a:** Given a running server, when `GET /` is requested, then the HTML console is served with the sidebar, chat area, live activity panel, approval modal, and dashboard tab.

## 5. Edge cases
- Sending an approval request when no approval is pending returns HTTP 409.
- Sending a message or approval for an unknown `thread_id` returns HTTP 404 (or creates/rejects cleanly; `POST /api/chats/{id}/messages` for unknown ID returns HTTP 404 so stale tabs are caught).
- Calling `GET /api/summary` or `GET /api/logs?last=20` before any log file exists returns all-zero counts and an empty list.
- Multiple rapid chats or two separate `create_app()` instances in tests never share store tickets, refunds, or chat history.

## 6. Not included
- Login and user accounts
- Database persistence across server restarts
- Real payments, SMS, or WhatsApp integration
- Real customer data or file uploads
- Node.js, npm, or frontend build steps

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Frontend stack? | Plain HTML, CSS, and JavaScript served by FastAPI from `frontend/`, no npm or build step. |
| New Python packages? | `fastapi`, `uvicorn`, and `httpx` (for tests). |

## 8. Change log
- v1 (2026-12-18): first version
