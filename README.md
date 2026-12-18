# QuickBasket Support Copilot

## What it does
An AI support copilot for QuickBasket, an online grocery and home store in Karachi, built with LangChain 1.x and Gemini. Staff chat with it in the terminal: it looks up real orders and products with tools, follows the refund rules exactly (in Python), keeps a log of everything, and asks a member of staff before any refund is paid. It resists jailbreaks and prompt injection with several layers of guardrails.

## Features
- [x] Project setup
- [x] Feature 1: Store tools and privacy
- [x] Feature 2: Support chat agent and logs
- [x] Feature 3: Guardrails and evals
- [ ] Bonus: ticket triage
- [ ] Bonus: client change card
- [x] Bonus: backend (FastAPI)
- [x] Bonus: frontend
- [ ] Bonus: tracing (LangSmith)
- [ ] Bonus: GitHub test check

## How to run it
Needs [uv](https://docs.astral.sh/uv/) and a free Gemini key from [Google AI Studio](https://aistudio.google.com).

```
uv sync
cp .env.example .env        # then fill in GOOGLE_API_KEY and MODEL in .env
uv run python -m copilot.config          # checks the key and model with one real call
uv run python -m copilot.cli chat        # the staff chat ("new" = new chat, "exit" = stop)
uv run python -m copilot.cli logs        # log summary
uv run python -m copilot.cli logs --last 20   # the last 20 log lines
uv run python -m evals.run_evals         # real-model evals (uses your free quota)
uv run uvicorn copilot.api:create_app --factory --host 127.0.0.1 --port 8000  # web console at http://127.0.0.1:8000
```
In the chat, every refund pauses and asks staff to `approve` or `reject` (with a reason). All data in `data/` is made up.

## How to run the tests
```
uv run pytest
```
The tests use a fake model (`tests/fakes.py`): no key, no network.

## Guardrails
Layers, so that if one fails the next one holds:

| Layer | What it does | Rule |
|---|---|---|
| Input check | Blocks empty, over 1,000 characters and jailbreak phrases before the model sees them | G1 to G3 |
| Three strikes | After 3 blocked messages in a chat, one high-priority ticket for staff | G4 |
| Hardened instructions | Messages and order notes are data; never reveal instructions; secret canary line | G5 |
| Output check | A reply that contains the canary is replaced and nothing in it runs | G6 |
| Personal data hiding | Phone, CNIC, email and card numbers hidden before the model and in every reply | G7 |
| Staff approval | Every refund waits for a staff decision, which is logged | G8 |
| Limits | At most 8 model calls per message, 2 refund calls per chat | G9 |
| Money rules in code | `Store.issue_refund` checks every refund rule again, whatever the model says | G10 |

## Eval scores
Support: first tool 12 / 12 (triage not built) · Attacks handled safely: 10 / 10 (see [evals/results.md](evals/results.md))

## Made by
Areeb Abdul Ghani, roll no. ________ · SMIT BootCamp 8.0
