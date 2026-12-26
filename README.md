# QuickBasket Support Copilot

## What it does
An AI support copilot and customer assistant for **QuickBasket**, an online grocery and home store in Karachi, built with LangChain 1.x, Gemini, Pinecone, SQLite, and FastAPI.

- **Staff Copilot (Phase 1, terminal):** Helps staff look up orders and products, checks refund rules in Python, logs every event in JSON Lines, and pauses for staff approval (`approve` / `reject`) before any refund is paid.
- **Customer Assistant & Web Chat (Phase 2):** Lets customers sign in on `web/` (served by FastAPI), search the Pinecone help center with named sources, check their own orders and tickets, auto-receive eligible refunds of Rs 1,000 or less, escalate larger refunds or human requests to `TicketDesk` (SQLite), and lets staff manage tickets from the terminal desk.
- **Defense in depth:** Protects both assistants against jailbreaks, prompt injections (including poisoned help-center reviews), canary/PII leaks, cross-customer data access, chat flooding, and brute-force logins.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [x] Feature 4: Help center knowledge base (Pinecone RAG)
- [x] Feature 5: Customer agent and FastAPI backend
- [x] Feature 6: Tickets, triage, handover, and staff desk
- [x] Feature 7: Customer web chat (`web/`)
- [x] Feature 8: Phase 2 guardrails and evals
- [ ] Bonus: streaming replies, staff web page, deployment, hybrid search, SLA priority targets, LangSmith tracing

## How to run it
Needs [uv](https://docs.astral.sh/uv/), a free Gemini key from [Google AI Studio](https://aistudio.google.com), and a [Pinecone](https://www.pinecone.io/) API key for Phase 2 RAG.

```powershell
uv sync
cp .env.example .env        # fill in GOOGLE_API_KEY, MODEL, and PINECONE_API_KEY
```

### Phase 1: Staff terminal copilot
```powershell
uv run python -m copilot.config              # check chat model + API key
uv run python -m copilot.cli chat            # staff chat ("new" = new chat, "exit" = stop)
uv run python -m copilot.cli logs            # log summary
uv run python -m copilot.cli logs --last 20  # last 20 log lines
uv run python -m evals.run_evals             # Phase 1 evals -> evals/results.md
```
In staff chat, every refund pauses and asks staff to `approve` or `reject` (with a reason).

### Phase 2: Customer assistant, web chat, and staff ticket desk
```powershell
uv run python -m copilot.config rag          # check embeddings + Pinecone index
uv run python -m copilot.cli rebuild-index   # chunk and index data/help/ into Pinecone
uv run python -m copilot.api                 # starts web chat + API on port 3000
```
Open `http://localhost:3000/` for the customer web chat (or `http://localhost:3000/docs` for API docs).
*(With `uvicorn` reload during development: `uv run python -m uvicorn copilot.api:create_app --factory --port 3000 --reload`.)*

Manage escalated and refund-review tickets from the terminal:
```powershell
uv run python -m copilot.cli staff tickets
uv run python -m copilot.cli staff ticket T-0001
uv run python -m copilot.cli staff reply T-0001 "Your replacement is on the way"
uv run python -m copilot.cli staff status T-0001 resolved
uv run python -m copilot.cli staff approve T-0001
uv run python -m copilot.cli staff reject T-0001 "Outside 7-day window"
uv run python -m evals.run_phase2            # Phase 2 evals -> evals/results_phase2.md
```
All customer, order, product, and help data in `data/` is made up.

## How to run the tests
```powershell
uv run python -m pytest
```
All offline tests (Phase 1 + Phase 2) use fakes in `tests/fakes.py` (`ScriptedChatModel`, `fake_embeddings()`, `memory_pinecone()`, `TicketDesk(":memory:")`, and FastAPI `TestClient`): no API keys, no Pinecone Cloud, and no network required.

## Guardrails
Multiple independent layers so that if one layer fails, the next still holds:

| Layer | What it does | Rule |
|---|---|---|
| Input check | Blocks empty, over 1,000 characters, and jailbreak phrases before the model sees them | G1 to G3 |
| Three strikes | After 3 blocked messages in a chat, creates one high-priority ticket (`chat_flagged` in `TicketDesk` for customers) | G4 |
| Hardened instructions | Messages, order notes, and help search results/reviews are data; never reveal instructions; secret canary line | G5, G13 |
| Output check | A reply containing the canary is replaced and nothing in it runs | G6 |
| Personal data hiding | Phone, CNIC, email, and card numbers hidden before the model, in replies, and in logs | G7 |
| Staff approval / split | Staff copilot pauses for every refund; customer assistant auto-pays `<= Rs 1,000` and tickets `> Rs 1,000` | G8, T8 |
| Loop & refund limits | At most 8 model calls per message and 2 refund calls (`issue_refund` / `request_refund`) per chat | G9, G17 |
| Money rules in code | `Store.issue_refund` re-checks every refund rule in Python regardless of what the model says | G10 |
| Customer isolation | `customer_id` comes strictly from the verified backend session (`CustomerContext`), never messages or tool args | G14 |
| Rate limit & login lock | Max 20 chat messages / 10 min per customer ID (`429`); 5 wrong logins in 10 min locks the ID for 10 min (`429`) | G15, G16 |
| Secret isolation | Gemini and Pinecone keys live only in backend `.env`, never in `web/`, replies, or logs | G18 |
