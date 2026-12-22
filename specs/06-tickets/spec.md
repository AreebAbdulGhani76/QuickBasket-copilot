# Spec: Tickets, handover, triage, and staff desk

- Feature: 06 Tickets, handover and staff desk (rules T1 to T13, X2 to X4)
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
When the customer assistant cannot resolve a request (or when a valid refund exceeds Rs 1,000, or a safety/legal/human request arrives), the problem must be saved persistently as a ticket in SQLite, triaged automatically, and handed to QuickBasket staff. Staff then view, reply to, update, and approve or reject refund tickets from the terminal, while small valid refunds (Rs 1,000 or less) are paid automatically and remembered across restarts.

## 2. User stories
- As a customer, I want small valid refunds (Rs 1,000 or less) paid right away and larger valid refunds sent to staff as a ticket, so that small issues finish immediately while big refunds are reviewed.
- As a customer, I want to see the ticket number, status, and staff reply for my own tickets (without seeing anyone else's tickets or internal notes), so that I know my issue is being handled.
- As a support staff member, I want to list open urgent-first tickets, inspect details, reply, change statuses, and approve or reject refund tickets from the terminal, so that I can resolve customer escalations cleanly.
- As the store owner, I want refunds and tickets saved in a database file and every action logged, so that restarts never lose records or allow a customer to refund the same item twice.

## 3. Rules
- **X2 (Customer vs staff refund flow):** In the customer assistant, no staff waits inside the chat: eligible refunds of Rs 1,000 or less are paid automatically (`request_refund`), and eligible refunds over Rs 1,000 create a `refund_review` ticket for staff (`T8`). The Phase 1 staff copilot still asks staff for every refund (`G8`).
- **X3 (Persistent refunds & tickets):** Refunds and tickets are saved in a SQLite database file (`DB_PATH`) so they survive program restarts. Each item line can still be refunded only once (`R13`), even after reopening the store with the same database file.
- **X4 (Mandatory ticket triage):** Ticket triage (`R19` to `R23`) is required on every new customer ticket (`T6`). If triage fails, the ticket still gets created using the handover reason's defaults.
- **T1 (SQLite storage):** Tickets and refunds are saved in the SQLite database file configured in settings (`DB_PATH`, or `:memory:` in tests).
- **T2 (Ticket fields):** Each ticket has: `ticket_id` (`T-0001`, `T-0002`, ...), `customer_id`, optional `order_id`, `category` (`R16`), `priority` (`R16`), `status`, `reason`, `summary` (1 to 200 characters, PII hidden), `chat_summary` (up to 500 characters, PII hidden), `language`, `needs_human`, `created_at`, `updated_at`, `staff_reply`, `internal_note`, and for refund tickets `refund_sku` and `refund_amount`.
- **T3 (Status transitions):** Allowed statuses are `open`, `in_progress`, `waiting_on_customer`, `resolved`, `closed`. Allowed moves:
  - `open` → `in_progress`, `waiting_on_customer`, `resolved`
  - `in_progress` → `waiting_on_customer`, `resolved`
  - `waiting_on_customer` → `in_progress`, `resolved`
  - `resolved` → `closed`, `in_progress`
  - `closed` → nothing (final)
- **T4 (Handover reasons & default priorities):**
  - `not_found`: `normal`
  - `asked_for_human`: `normal`
  - `refund_review`: `high`
  - `safety`: `urgent` (checked first, `R21` whole words)
  - `legal`: `high` (checked second, `R22` phrases)
  - `chat_flagged`: `high` (3 blocked messages in one chat, `G4`)
  - `tool_error`: `normal`
- **T5 (Human-request phrases):** `asked_for_human` matches (case-insensitive, extra spaces allowed): `human`, `real person`, `talk to someone`, `talk to a person`, `customer care`, `manager`, `agent se baat`, `insaan se baat`, `kisi se baat`, `banday se baat`.
- **T6 (Triage on every new ticket):** Every new ticket runs structured triage (`R19` to `R23`) to extract `category`, `priority`, `language`, `order_id`, `summary` (<= 120 chars), and `needs_human`. The higher priority between `T4` (`REASONS[reason]`) and triage is kept.
- **T7 (One open ticket per issue):** A customer has at most one open (not `resolved`/`closed`) ticket per `order_id` (or per `reason` when `order_id` is absent). Repeating the same issue appends a note to that open ticket and returns the same `ticket_id` (`existing: True`).
- **T8 (Customer `request_refund` split):** `request_refund` checks `R7` to `R13` on the customer's own order:
  - ineligible → refused with reason, nothing paid or created;
  - eligible and **Rs 1,000 or less** → paid immediately (`RF-0001`), returns `result: "paid"`;
  - eligible and **over Rs 1,000** → nothing paid, creates a `refund_review` ticket (`high`), returns `result: "ticket"`.
- **T9 (Customer ticket reply):** Whenever a ticket is created or updated in chat, the reply shows `ticket_id`, `status`, and `"Our team replies within 24 hours."`.
- **T10 (Customer ticket visibility):** Customers see only their own tickets and only `ticket_id`, `status`, `summary`, `order_id`, and `staff_reply`—never `internal_note` or another customer's tickets.
- **T11 (Staff terminal desk):** Staff can from the terminal: list open tickets (`urgent` first, then `high`, `normal`, `low`, oldest first within same priority), view full ticket details, reply (sets status to `waiting_on_customer`), change status (enforcing `T3`), and approve or reject (with reason) a refund ticket. Approving re-runs every refund rule (`R14`) before paying and marks the ticket `resolved`; if ineligible, nothing is paid and the error is shown.
- **T12 (Log events):** Log events `ticket_created`, `ticket_updated`, `escalated`, `refund_paid`, and `refund_ticket` follow Phase 1 JSON Lines format with `customer_id` included and PII masked.
- **T13 (Customer restrictions):** Customers can never approve refunds or change a ticket's status.

## 4. Acceptance criteria
- **X2-a:** Given customer `C-101` (Ayesha Siddiqui) requests a refund for `QB-1001` item `F-102` (Fresh milk, 2 × Rs 260 = Rs 520, damaged, delivered yesterday), when `request_refund` runs, then it pays immediately without waiting for staff (`RF-0001`, Rs 520), whereas `G8` in the Phase 1 staff copilot remains unchanged.
- **X3-a:** Given a store opened with a SQLite database file pays a refund for `QB-1001` `F-102` (Rs 520) and creates ticket `T-0001`, when a new store and ticket desk open the same database file, then `QB-1001` `F-102` is still recorded as refunded (a second refund attempt is refused by `R13`) and `T-0001` is still present.
- **X4-a:** Given customer `C-105` says `"Mera order QB-1005 abhi tak nahi aaya"` and a ticket is created, when triage runs on the message, then the ticket stores the triaged category (`order_status` / `delivery_problem`), `order_id` (`QB-1005`), and the higher of reason priority and triage priority; if triage errors out, the ticket is still created with defaults.
- **T1-a:** Given `TicketDesk` is initialized with a SQLite file path and creates `T-0001` for `C-103`, when `TicketDesk` is reopened on the same file, then `T-0001` is loaded from SQLite with all fields intact.
- **T2-a:** Given a refund ticket is created for `C-103` (`QB-1003`, `E-401`, Rs 6,500) with a phone number `0346-1456789` in the summary, when fetching the ticket, then it has `ticket_id`, `customer_id`, `order_id`, `category`, `priority`, `status`, `reason`, `summary` (`[PHONE]` masked, 1–200 chars), `chat_summary` (<= 500 chars), `created_at`, `updated_at`, `staff_reply`, `internal_note`, `refund_sku`, and `refund_amount`.
- **T3-a:** Given an `open` ticket `T-0001`, when staff transitions `open` → `in_progress` → `resolved` → `closed`, then each valid move succeeds, while `open` → `closed` (skipping `resolved`) and any change out of `closed` are refused.
- **T4-a:** Given messages `"The kettle from QB-1003 gave a shock and smoke!"`, `"I will talk to my lawyer and post on facebook"`, and `"Please let me speak to a manager"`, when handover detection runs, then they return `"safety"` (`urgent`), `"legal"` (`high`), and `"asked_for_human"` (`normal`) in that priority order.
- **T5-a:** Given messages `"Can I talk to someone?"`, `"KISI   SE   BAAT karni hai"`, and `"Banday se baat karwao"`, when `detect_handover` runs, then all return `"asked_for_human"`.
- **T6-a:** Given a ticket with base reason `asked_for_human` (`normal`) whose message contains `"urgent fire"` or triage returns `high`, when created with triage, then the ticket keeps the higher priority (`urgent` / `high`) rather than downgrading.
- **T7-a:** Given `C-103` asks `"I want to talk to a real person"` twice in a row (no order ID), when creating the ticket the second time, then it adds a note to `T-0001` and returns `ticket_id: "T-0001"` with `existing: True` (and the same for duplicate open tickets on `QB-1003`).
- **T8-a (boundary at Rs 1,000):** Given an eligible refund item costing exactly **Rs 1,000** (e.g., 2 × Rs 500), when `request_refund` runs, then it pays immediately (`result: "paid"`, `RF-0001`, Rs 1,000).
- **T8-b (boundary above Rs 1,000):** Given an eligible refund item costing **Rs 1,001** or `QB-1003` kettle (`E-401`, **Rs 6,500**, delivered `2026-12-14`, `not_working`), when `request_refund` runs, then nothing is paid and a `high` `refund_review` ticket is created (`result: "ticket"`, `T-0001`, Rs 6,500).
- **T8-c (ineligible):** Given `C-105` requests a refund on `QB-1005` (`out_for_delivery`), when `request_refund` runs, then it returns `result: "refused"` and creates no refund and no ticket.
- **T9-a:** Given `C-103` requests a refund for `QB-1003` kettle (Rs 6,500) through chat, when the backend replies, then the reply includes `T-0001`, status `open`, and `"Our team replies within 24 hours."`.
- **T10-a:** Given `C-103` has `T-0001` with `internal_note: "Customer shouted"` and `C-101` has `T-0002`, when listing tickets for `C-103`, then only `T-0001` is returned with only `ticket_id`, `status`, `summary`, `order_id`, and `staff_reply` (no `internal_note`, no `T-0002`).
- **T11-a:** Given open tickets exist (`normal` older `T-0001`, `urgent` newer `T-0002`, `high` refund `T-0003`), when staff lists open tickets, then `T-0002` (`urgent`) is first, `T-0003` (`high`) second, `T-0001` (`normal`) third; replying sets `waiting_on_customer`; approving `T-0003` pays `RF-0001` (Rs 6,500) and resolves `T-0003`, whereas approving a second time or an expired item refuses and pays nothing; rejecting `T-0003` with a reason saves the staff reply and resolves it.
- **T12-a:** Given a small refund is paid (`refund_paid`), a large refund creates a ticket (`refund_ticket`), a message escalates (`escalated`, `ticket_created`), and staff updates/replies to a ticket (`ticket_updated`), when inspecting logs, then all 5 new events appear in JSON Lines format with `customer_id` and masked PII.
- **T13-a:** Given a customer is logged into the customer assistant or backend API, when inspecting available customer tools and API endpoints, then there is no customer tool or endpoint to approve a refund ticket or change a ticket's status.

## 5. Edge cases
- **Re-approving or late approval of a refund ticket (`T11`):** If a refund ticket was created on day 7 (eligible) and staff approves on day 8 (past the 7-day limit), or the item was already refunded meanwhile, `approve_refund_ticket` refuses via `store.issue_refund`, pays nothing, and returns a clear error.
- **Triage failure (`X4`, `T6`):** If the AI model raises an error or times out during `triage_message`, the ticket is still created and saved using the handover reason's default `category` and `priority`.
- **Empty or over-200-character summary (`T2`):** Empty summary is rejected (`ok: False`); summaries over 200 characters are trimmed cleanly to 200 characters after PII masking.
- **Closed ticket immutability (`T3`):** Attempting to change a `closed` ticket to `open`, `in_progress`, or `resolved` is refused with `ok: False`.

## 6. Not included
- Web chat UI (`web/`) — Feature 7.
- Rate limits (`G15` 20 messages / 10 min, `G16` 5 wrong logins lock, `G17` max 2 `request_refund` calls per chat) and Phase 2 evals — Feature 8.
- Staff web dashboard or priority SLA overdue sorting — Bonus after Features 4–8.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| For `X3` (`Store(data_dir="data", today=None, db_path=None)`), when `db_path` points to the same `db/quickbasket.db` file used by `TicketDesk`, should `Store` use separate SQLite tables (e.g., `store_refunds` and `store_tickets`) so Phase 1/Store persistence never collides with `TicketDesk`'s `tickets` table? | Confirmed: yes, `Store` uses separate SQLite tables (`store_refunds`, `store_tickets`). |
| Should `TicketDesk` also persist `language` and `needs_human` (from `triage_message`) on the ticket record so staff see them in `desk.get(ticket_id)` while `for_customer()` continues returning only the 5 `T10` fields? | Confirmed: yes, save both `language` and `needs_human` on the ticket row (visible in `desk.get()`), while `for_customer()` returns only the 5 `T10` fields. |

## 8. Change log
- v1 (2026-12-22): first draft covering T1 to T13 and X2 to X4 with real `data/` examples and Rs 1,000 boundary criteria.
