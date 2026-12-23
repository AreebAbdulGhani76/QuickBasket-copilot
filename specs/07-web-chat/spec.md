# Spec: Customer web chat

- Feature: 07 Customer web chat (rules W1 to W8)
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket wants customers to chat with the AI support assistant from a clean, mobile-friendly web page rather than calling raw API endpoints. Customers sign in with their customer ID and the last 4 digits of their phone number, send messages with live feedback while waiting, see help sources and created ticket numbers, view their own tickets and staff replies, request a human agent, start a fresh chat, or log out safely—all without any API keys or secrets in the web page.

## 2. User stories
- As a customer, I want to sign in with my customer ID and last 4 phone digits and see a clear error if they are wrong, so that I can safely enter my support chat.
- As a customer, I want to type messages, see a "typing…" indicator while the assistant works (with Send disabled), and read the cited help sources under each answer, so that the chat feels clear and trustworthy.
- As a customer, I want to see my ticket number and status right in the chat when a ticket is created, open a "My tickets" view to read staff replies, or click "Talk to a person" to escalate to staff, so that I always know what is happening with my issue.
- As a customer on a mobile phone, I want "New chat" and "Log out" buttons and a layout that fits a phone screen cleanly without horizontal scrolling.
- As the store owner, I want zero API keys or secrets in the web page and all requests routed strictly to our own backend, so that credentials stay safe.

## 3. Rules
- **W1 (Login screen):** A login screen asks for customer ID (e.g., `C-101`) and the last 4 digits of the customer's phone number (e.g., `4567`). When login fails, it shows the backend's clear error message (e.g., `"Wrong customer ID or digits."`, or a polite rate-limit message if locked) without revealing whether the customer ID exists.
- **W2 (Chat screen & typing state):** Once logged in, the chat screen shows the conversation messages, a message input box, and a Send button. While waiting for the assistant's reply, the Send button is disabled and a `"typing…"` indicator is visible; both return to normal as soon as the reply (or error) arrives.
- **W3 (Answer sources):** Under each assistant reply that used help center results, the cited sources are displayed clearly (e.g., `Payment methods › Card on delivery`). Replies without sources do not show an empty or stale source block.
- **W4 (Ticket number & status in chat):** Whenever a chat turn creates or updates a ticket, the chat displays the ticket number (e.g., `T-0001`) and its status (e.g., `open`) alongside the reply.
- **W5 (My tickets view):** A `"My tickets"` view fetches and lists only the logged-in customer's tickets, showing each ticket's number, status, summary, optional order ID, and any staff reply (never internal notes).
- **W6 (Talk to a person):** A `"Talk to a person"` button triggers handover to QuickBasket staff (creating a ticket with reason `asked_for_human` via the chat endpoint) and shows the assistant's confirmation along with the ticket number and status.
- **W7 (New chat & Log out):** A `"New chat"` button starts a fresh conversation with a new chat ID and empty message list without logging out. A `"Log out"` button notifies the backend to invalidate the session, clears local session state, and returns to the login screen.
- **W8 (No secrets, backend-only, phone-friendly):** The web page contains no API keys, tokens, or secrets, makes requests only to our backend endpoints, and adapts cleanly to a phone-sized screen (e.g., 375 px wide) without overlapping controls or horizontal scrolling.

## 4. Acceptance criteria
- **W1-a:** Given a customer opens the web chat unauthenticated, when they enter `C-101` and wrong digits `0000`, then the login form shows `"Wrong customer ID or digits."` and stays on the login screen; when they enter `C-101` and `4567`, then the app switches to the chat screen showing `"Ayesha Siddiqui"`.
- **W2-a:** Given an authenticated customer (`C-101`) sends `"Can I pay with card?"`, while the request is in flight, then the Send button is disabled and `"typing…"` is visible; once the reply arrives, `"typing…"` disappears, Send is re-enabled, and both the customer message and assistant reply appear in the conversation.
- **W3-a:** Given the assistant replies to `"Can I pay with card?"` with source `Payment methods › Card on delivery`, when the message renders, then `"Payment methods › Card on delivery"` appears under that answer, and a later reply with no sources does not repeat turn 1's source.
- **W4-a:** Given customer `C-103` gets a ticket `T-0001` (`status: "open"`) created during a chat turn, when the reply renders, then the ticket badge displays `T-0001` and `open` under that message.
- **W5-a:** Given customer `C-103` has ticket `T-0001` with a staff reply `"Your replacement kettle is dispatched"`, when the customer opens `"My tickets"`, then `T-0001`, its status (`waiting_on_customer`), summary, and `"Your replacement kettle is dispatched"` are shown, with no internal notes or other customers' tickets.
- **W6-a:** Given an authenticated customer clicks `"Talk to a person"`, when the handover request completes, then a message is sent through chat that creates an `asked_for_human` ticket, and the chat shows the reply together with the ticket number and status.
- **W7-a:** Given an authenticated customer has messages in their current chat and clicks `"New chat"`, then the message list clears and subsequent messages use a brand-new chat ID; when they click `"Log out"`, the session ends on the backend, stored session state is cleared, and the login screen appears.
- **W8-a:** Given all files in the web folder, when inspected, then zero API keys or secret strings appear, every network call targets only our own backend endpoints, and the layout includes mobile viewport rules that keep controls usable on a 375 px phone screen.

## 5. Edge cases
- **Expired or invalid session (`401`):** If the backend returns unauthorized while chatting or loading tickets (e.g., server restarted or token expired), the app clears the stale session and returns to the login screen with a clear notice to sign in again.
- **Network or server error / rate limit (`429`, `5xx`):** If sending a message fails or hits a rate limit, `"typing…"` stops, the Send button re-enables, and a clear, friendly error message appears instead of freezing the UI.
- **Blank message submission:** Pressing Send or Enter with an empty or whitespace-only message does nothing and does not send a request.
- **Untrusted text in messages or ticket replies:** Customer messages, assistant replies, sources, and staff replies are rendered safely as plain text so HTML or script tags inside a message cannot execute in the browser.
- **Switching between Chat and My tickets on mobile:** Opening `"My tickets"` works cleanly on narrow screens and lets the customer return to `"Chat"` without losing their current chat messages.

## 6. Not included
- Streaming token-by-token replies (Bonus after Features 4–8).
- Staff web dashboard for replying or approving refunds (Bonus after Features 4–8).
- Real sign-up, password reset, or SMS OTP.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Plain HTML/CSS/JS served directly by FastAPI at `/` vs a separate Next.js app in `web/`? | Plain HTML/CSS/JS in `web/` served by FastAPI at `/`. |
| Create `feature/07-web-chat` branch from `feature/06-tickets` or `main`? | Create `feature/07-web-chat` from `feature/06-tickets`. |
| How should the `"Talk to a person"` button (`W6`) trigger handover? | Send `"Talk to a person"` via `POST /api/chat` so `detect_handover` creates the `asked_for_human` ticket and returns the reply + ticket badge. |

## 8. Change log
- v1 (2026-12-23): first draft covering W1 to W8 with FastAPI-served `web/` and phone-responsive layout.
