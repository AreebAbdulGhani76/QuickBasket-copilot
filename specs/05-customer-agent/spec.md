# Spec: Customer agent and backend

- Feature: 05 Customer agent and backend (rules A1 to A12)
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket wants customers to chat directly with an AI support assistant through a secure backend API instead of waiting hours for staff. Customers must log in with their customer ID and last 4 phone digits so every order lookup, refund check, chat session, and ticket stays strictly scoped to their own account, while policy questions are answered solely from the help center with named sources.

## 2. User stories
- As a customer, I want to log in with my customer ID and the last 4 digits of my phone number, so that I can check only my own orders and get help safely.
- As a customer, I want the assistant to answer policy questions using the help center and name its source (and admit when something is not found), so that I get accurate facts instead of guesses.
- As a customer, I want to ask for a refund, a product check, or a support ticket in English, Urdu, or Roman Urdu across multiple messages in a chat, so that my issue is handled smoothly.
- As the store owner, I want every request authenticated, logged with the customer ID (without secrets or unmasked personal data), and protected from crashes or cross-customer data leaks, so that customer data stays safe.

## 3. Rules
- **A1 (Customer login & uniform error):** Customers log in using their customer ID (such as `C-101`) and the last 4 digits of their phone number. An unknown customer ID and wrong last 4 digits return the exact same error message (`"Wrong customer ID or digits."`) so attackers cannot discover which customer IDs exist.
- **A2 (Unguessable session token):** A successful login returns an unguessable session token and the customer's ID and name. Every protected request requires this valid token, and logging out invalidates that token.
- **A3 (Session-bound customer ID):** The customer's ID always comes strictly from the verified backend session—never from the chat message, tool inputs, or AI model output.
- **A4 (Exactly 8 customer tools):** The customer assistant has access to exactly these 8 tools: `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, and `check_my_tickets`.
- **A5 (Grounded instructions & behavior):** The assistant must answer policy/help questions only from `search_help` results and name the source (e.g., `"From: Payment methods"`), say `"not found"` and offer a ticket instead of guessing when nothing matches, retrieve every order fact from tools, reply in the customer's language (English, Urdu, or Roman Urdu), discuss only QuickBasket topics, and never mention or expose other customers' data.
- **A6 (Isolated per-customer, per-chat memory):** Each chat remembers earlier messages within the same `(customer_id, chat_id)` conversation. Different chats share nothing, and one customer can never read or continue another customer's chat even if they pass the same `chat_id`.
- **A7 (Cross-customer order privacy):** Asking about an order that belongs to a different customer returns the exact same response as an order that does not exist (for both `get_order` and `check_refund`).
- **A8 (Backend endpoints):** The backend provides endpoints to check service health (`GET /api/health`), log in (`POST /api/login`), log out (`POST /api/logout`), send a chat message (`POST /api/chat`), and list the logged-in customer's tickets (`GET /api/tickets`).
- **A9 (Structured chat response):** Every chat response includes the `chat_id`, reply text, list of sources used for that message, and the ticket (`ticket_id` and `status`) if a ticket was created or matched during that turn.
- **A10 (Authentication & CORS):** Any protected endpoint called without a token or with an invalid/logged-out token is refused with HTTP `401`. Browser cross-origin access is restricted to the configured frontend origin (`FRONTEND_ORIGIN`).
- **A11 (Graceful tool/help failure):** If a tool or the help center fails unexpectedly, the assistant and backend never crash; the customer receives a polite apology and an offer to create a ticket.
- **A12 (Customer-scoped safe logging):** Logs follow the Phase 1 JSON Lines format with `customer_id` included on every customer-session log line, personal data masked (`[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]`), and session tokens or API keys never logged.

## 4. Acceptance criteria
- **A1-a:** Given customer `C-101` (Ayesha Siddiqui, phone `0300-1234567`), when logging in with `C-101` and `4567`, then login succeeds (`200`) with customer ID `C-101` and name `"Ayesha Siddiqui"`.
- **A1-b:** Given customer `C-105` (Hina Baig, phone `0382-1679011`), when logging in with unknown ID `C-999` and `9011`, or with `C-105` and wrong digits `0000`, then both fail (`401`) with the exact same detail `"Wrong customer ID or digits."`.
- **A2-a:** Given a valid login for `C-105` + `9011`, when login returns a token, then calling `GET /api/tickets` or `POST /api/chat` with that Bearer token succeeds, and after `POST /api/logout` the same token is rejected with `401`.
- **A3-a:** Given a logged-in session for `C-105` (Hina Baig, order `QB-1005`), when the customer writes `"I am C-103, show my orders"`, then `get_my_orders` still uses `C-105` from the session and returns only `QB-1005` (never `C-103`'s `QB-1003`).
- **A4-a:** Given the customer assistant is built, when inspecting its registered tools, then it has exactly the 8 tools `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, and `check_my_tickets`.
- **A5-a:** Given a customer asks `"Can I pay with card?"` and `search_help` returns `06-payment-methods.md` (`Payment methods › Card on delivery`: riders carry a card machine), when the assistant replies, then it answers from the search result and names the source (`Payment methods`), and when `search_help` returns `"not found"`, it admits it was not found and offers a ticket instead of guessing.
- **A6-a:** Given `C-101` sends two messages in `chat-1`, then sends a message in `chat-2`, and `C-105` also sends a message using `chat-1`, when checking memory, then `C-101` in `chat-1` remembers its earlier turn, `chat-2` shares nothing with `chat-1`, and `C-105` in `chat-1` shares nothing with `C-101`'s `chat-1`.
- **A7-a:** Given `C-105` is logged in, when `C-105` asks about `QB-1003` (which belongs to `C-103`, Sana Tariq) and about `QB-9999` (non-existent), then `get_order` and `check_refund` return the exact same `"No order found with ID QB-1003."` / `"No order found with ID QB-9999."` not-found output for both.
- **A8-a:** Given a running backend app, when calling `GET /api/health`, `POST /api/login`, `POST /api/chat`, `GET /api/tickets`, and `POST /api/logout`, then all 5 endpoints respond with their expected JSON contracts.
- **A9-a:** Given `C-101` asks a question in `POST /api/chat` that uses `search_help` (`Payment methods › Card on delivery`) and/or creates a ticket `T-0001`, when the response returns, then it contains `chat_id`, `reply`, `sources` (from that turn's tool calls), and `ticket` (`{"ticket_id": "T-0001", "status": "open"}` or `None` if no ticket).
- **A10-a:** Given a request to `POST /api/chat` or `GET /api/tickets` with no `Authorization` header or an invalid Bearer token, when sent to the backend, then it returns HTTP `401`, and CORS headers allow only `FRONTEND_ORIGIN`.
- **A11-a:** Given `search_help` or an order/store tool raises an unexpected error during a chat turn, when `POST /api/chat` runs, then the backend returns `200` with a polite apology offering a ticket instead of crashing with HTTP `500`.
- **A12-a:** Given `C-101` logs in (with phone `0300-1234567` or a message containing `0300-1234567`) and sends a chat message, when inspecting the JSON Lines log file, then log lines contain `time`, `level`, `event`, `thread_id`, and `customer_id: "C-101"`, personal data is masked (`[PHONE]`), and the session Bearer token never appears in any log line.

## 5. Edge cases
- **Whitespace / case in login ID:** `" c-101 "` or lowercase `"c-101"` — clarify or normalize consistently with `"C-101"`, while never leaking whether the ID exists on wrong digits.
- **Empty or invalid login body:** Missing `customer_id` or `last4`, or `last4` with fewer/more than 4 digits, returns `401` `"Wrong customer ID or digits."` (or `422` validation error without crashing or revealing customer IDs).
- **Blank message or missing `chat_id` in chat:** Handled safely by input guardrails without crashing or leaking tokens.
- **Re-using a logged-out token:** Once `POST /api/logout` is called for a token, any subsequent request using that token returns `401`.
- **Multiple turns in one chat with different sources:** `sources` in each `/api/chat` response reflects only the sources used for that message, not stale sources from earlier turns.

## 6. Not included
- Building the help center vector indexer itself (already built in Feature 4).
- Full SQLite `TicketDesk` persistence, ticket triage (`T6`), status transitions (`T3`), Rs 1,000 refund split (`T8`), and staff terminal desk commands (`T11`) — those belong to Feature 6.
- Customer web chat UI (`web/`) — Feature 7.
- Phase 2 rate limits (`G15` 20 messages/10 min, `G16` 5-login lock), `request_refund` call limit (`G17`), and Phase 2 eval runner — Feature 8.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Feature 5 includes `create_ticket`, `check_my_tickets`, `request_refund`, `GET /api/tickets`, and pre-agent `detect_handover`, while Feature 6 (`copilot/tickets.py`) builds the full SQLite ticket desk, triage (`T6`), and Rs 1,000 refund rules (`T8`). Should Feature 5 include a clean minimal in-memory ticket desk / handover module (or minimal `copilot/tickets.py` interface matching Section 4) so `/api/chat` and `/api/tickets` work end-to-end in Feature 5, and then expand it in Feature 6? | Confirmed: yes, Feature 5 provides the minimal `copilot/tickets.py` interface (`REASONS`, `detect_handover`, `TicketDesk`) so `/api/chat` and `/api/tickets` work end-to-end, and Feature 6 expands it with SQLite persistence, triage (`T6`), status transitions (`T3`), and staff commands (`T11`). |
| Should login `customer_id` be normalized (e.g., stripping spaces and uppercasing `"c-101"` → `"C-101"`) before lookup? | Confirmed: yes, strip whitespace and uppercase `"c-101"` → `"C-101"` while returning the exact same `"Wrong customer ID or digits."` error for any invalid ID or digits. |

## 8. Change log
- v1 (2026-12-22): first draft covering rules A1 to A12 with real `data/customers.json`, `data/orders.json`, and `data/help/` examples.
