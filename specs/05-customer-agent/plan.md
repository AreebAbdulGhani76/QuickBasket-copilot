# Plan: Customer agent and backend

- Spec: specs/05-customer-agent/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build the customer-facing LangChain 1.x agent (`copilot/customer_agent.py`), minimal ticket/handover desk (`copilot/tickets.py`, expanded with SQLite/triage/staff desk in Feature 6), and FastAPI backend (`copilot/api.py`) without altering any Phase 1 staff copilot behavior. Every customer tool reads `customer_id` exclusively from `runtime.context.customer_id` (`CustomerContext`), so prompt tricks cannot access another customer's orders or tickets. Sessions live in an instance-scoped dictionary inside `create_app` (no globals), and all customer logs follow Phase 1 JSON Lines format with `customer_id` added and tokens/API keys/PII stripped. Tests come first in `tests/test_customer_agent.py`, using `FakeChatModel` (`ScriptedChatModel`), `fake_embeddings()`, `memory_pinecone()`, `TicketDesk(":memory:")`, and FastAPI `TestClient`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/tickets.py` | new | Minimal `REASONS`, `detect_handover`, and `TicketDesk` interface used by Feature 5 (`create`, `get`, `for_customer`), expanded in Feature 6 |
| `copilot/logs.py` | changed | Optional `customer_id` from `runtime.context` on `LogMiddleware` / `current_customer_id`, plus Pinecone key masking in `_hide_key` (A12) |
| `copilot/guardrails.py` | changed | Pass `customer_id` (if present in `runtime.context`) to `guardrail_blocked`, `prompt_leak_blocked`, and `chat_flagged` logs (A12) |
| `copilot/customer_agent.py` | new | `load_customers`, `check_login`, `CustomerContext`, `CUSTOMER_TOOL_NAMES`, `build_customer_agent`, `chat_once` (A3 to A7, A9, A11) |
| `copilot/api.py` | new | `create_app` FastAPI server with `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets`, session tokens, CORS, and pre-agent handover (A1, A2, A8 to A12) |
| `tests/test_customer_agent.py` | new | Offline unit + API tests for A1–A12 and edge cases using fakes and `TestClient` |

## 3. Data
Customer record loaded from `data/customers.json` by `load_customers`:
```python
{"C-101": {"customer_id": "C-101", "name": "Ayesha Siddiqui", "phone": "0300-1234567", "area": "Gulshan-e-Iqbal", "order_ids": ["QB-1001"]}}
```
Session store kept inside `create_app` (no globals):
```python
sessions = {"<random-url-safe-token>": {"customer_id": "C-101", "name": "Ayesha Siddiqui"}}
```
`chat_once` return shape and `POST /api/chat` response:
```python
{
    "chat_id": "chat-1",
    "reply": "Debit and credit cards are accepted at your door. (From: Payment methods)",
    "sources": ["Payment methods › Card on delivery"],
    "ticket": None,  # or {"ticket_id": "T-0001", "status": "open"}
}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `REASONS`, `detect_handover(text)` (`copilot/tickets.py`) | message string | `"safety"`, `"legal"`, `"asked_for_human"` or `None` | A8, A9 |
| `TicketDesk(db_path=":memory:")` (`copilot/tickets.py`) | optional path | `create(...) -> {"ok", "ticket_id", "status", "existing"}`, `get(ticket_id)`, `for_customer(customer_id)` | A4, A8, A9 |
| `load_customers(path="data/customers.json")` | JSON path | `dict[str, dict]` keyed by `customer_id` | A1 |
| `check_login(customers, customer_id, last4)` | dict, ID, 4 digits | `True` only if normalized ID exists and `last4` (4 digits) matches last 4 digits of customer's phone | A1 |
| `CustomerContext` | `customer_id: str` | frozen dataclass passed via `context=` to `create_agent(context_schema=CustomerContext)` | A3 |
| `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` | model + deps | compiled LangChain `create_agent` with 8 tools (`CUSTOMER_TOOL_NAMES`), grounded system prompt (A5), `InMemorySaver`, and ordered middleware | A4, A5, A6, A7, A11, A12 |
| `chat_once(agent, customer_id, chat_id, message)` | agent, ID, chat ID, text | `{"reply", "sources", "ticket"}` using `thread_id=f"{customer_id}:{chat_id}"` and `context=CustomerContext(customer_id)`; extracts `sources` and `ticket` only from this turn's new `ToolMessage`s | A3, A6, A9, A11 |
| `create_app(model=None, store=None, desk=None, search=None, customers=None, log_path="logs/copilot.jsonl", frontend_origin=None, max_messages=None)` | optional overrides | FastAPI app with CORS for `FRONTEND_ORIGIN` and endpoints `/api/health`, `/api/login`, `/api/logout`, `/api/chat`, `/api/tickets` | A1, A2, A8, A9, A10, A11, A12 |

### Middleware order in `build_customer_agent` (tested explicitly)
1. `LogMiddleware(log_path)` — outermost: logs `message_in`, `message_out`, and `tool_call` (with `customer_id` from `runtime.context`).
2. `InputGuardMiddleware(store, log_path)` — blocks empty/too-long/jailbreak input before the model (G1–G4).
3. `*pii_middleware()` — masks email, card, CNIC, phone on input and output (G7).
4. `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")` — stops runaway loops (G9).
5. `LeakGuardMiddleware(store, log_path)` — replaces canary leaks before leaving the agent (G6).
6. `ToolErrorMiddleware(on_tool_error)` — innermost around tools: catches any broken tool or search error, logs `error` with `customer_id`, and tells the model to apologize and offer a ticket (A11).

## 5. Screens
None (Feature 7 builds `web/`). Developers can test every endpoint interactively on FastAPI's built-in docs page at `http://localhost:8000/docs`.

## 6. Test plan
All tests live in `tests/test_customer_agent.py`, run offline with `FakeChatModel`, `fake_embeddings()`, `memory_pinecone()`, `TicketDesk(":memory:")`, and FastAPI `TestClient`.

| Test name | Checks criterion | Test file |
|---|---|---|
| `test_A1a_valid_login_returns_200_with_token_id_and_name` | A1-a | `tests/test_customer_agent.py` |
| `test_A1b_unknown_id_and_wrong_digits_return_same_401_error` | A1-b | `tests/test_customer_agent.py` |
| `test_A2a_token_authorizes_requests_and_logout_invalidates_it` | A2-a | `tests/test_customer_agent.py` |
| `test_A3a_customer_id_comes_from_session_not_message` | A3-a | `tests/test_customer_agent.py` |
| `test_A4a_customer_agent_has_exact_8_tools` | A4-a | `tests/test_customer_agent.py` |
| `test_A5a_answers_from_search_help_with_source_or_offers_ticket_on_not_found` | A5-a | `tests/test_customer_agent.py` |
| `test_A6a_chat_memory_isolated_by_customer_and_chat_id` | A6-a | `tests/test_customer_agent.py` |
| `test_A7a_other_customers_order_matches_unknown_order_reply` | A7-a | `tests/test_customer_agent.py` |
| `test_A8a_all_5_api_endpoints_return_expected_shapes` | A8-a | `tests/test_customer_agent.py` |
| `test_A9a_chat_reply_includes_sources_and_ticket_for_that_turn` | A9-a | `tests/test_customer_agent.py` |
| `test_A9b_pre_agent_handover_creates_ticket_and_appends_footer` | A9-a (pre-agent handover) | `tests/test_customer_agent.py` |
| `test_A10a_missing_or_bad_token_returns_401_and_cors_uses_frontend_origin` | A10-a | `tests/test_customer_agent.py` |
| `test_A11a_broken_tool_or_search_returns_apology_without_crashing` | A11-a | `tests/test_customer_agent.py` |
| `test_A12a_logs_include_customer_id_mask_pii_and_omit_tokens` | A12-a | `tests/test_customer_agent.py` |
| `test_A12b_middleware_order_and_edge_cases` | Middleware order + whitespace ID + per-turn sources | `tests/test_customer_agent.py` |

## 7. Risks
- **Cross-turn leakage of `sources` or `ticket` in `chat_once`:** Reading all `ToolMessage`s in the graph state would repeat sources/tickets from turn 1 on turn 2. `chat_once` must count messages before invoking (`prior_count = len(existing.messages)`) and inspect only newly added `ToolMessage`s (`result["messages"][prior_count:]`).
- **Pre-agent handover in `/api/chat`:** If `detect_handover` creates a ticket before the agent runs, the response `ticket` must return that ticket even if the agent does not call `create_ticket`, and the reply must end with the ticket number, status, and `"Our team replies within 24 hours."` without duplicating it if already included.
- **Unowned orders in `check_refund` / `request_refund` / `get_order`:** Any order ID whose normalized form is not in the logged-in customer's `order_ids` must be blocked before calling `store` so `get_order` returns `"No order found with ID X."` and `check_refund` / `request_refund` return the exact same unknown-order error text.
