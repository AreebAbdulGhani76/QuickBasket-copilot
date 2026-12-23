# Tasks: Phase 2 guardrails and evals

- Plan: specs/08-guardrails-evals/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1 to G10, G13 to G18, E1 to E3): Write all 13 offline guardrail and eval-helper tests from the test plan (red) | Files: tests/test_guardrails_phase2.py | Done when: `tests/test_guardrails_phase2.py` runs and fails on the missing G4 `TicketDesk` integration, G15/G16 rate limits, G17 `request_refund` cap, and `evals/run_phase2.py`
- [x] 2 (G4, G17): Pass optional `desk` into `InputGuardMiddleware`/`LeakGuardMiddleware` for `chat_flagged` tickets and add `ToolCallLimitMiddleware(tool_name="request_refund", thread_limit=2)` in `copilot/customer_agent.py` | Files: copilot/guardrails.py, copilot/customer_agent.py | Done when: `test_G1_to_G3` through `test_G10`, `test_G13`, `test_G14`, `test_G17`, and all Phase 1 `tests/test_guardrails.py` + `tests/test_customer_agent.py` pass
- [x] 3 (G15, G16, G18): Implement `G15` (20 messages / 10 min per customer ID) and `G16` (5 wrong logins / 10 min lock) with `rate_limited` logs and `429` responses in `copilot/api.py` | Files: copilot/api.py | Done when: `test_G15`, `test_G16`, `test_G18`, and `tests/test_web_chat.py` pass
- [x] 4 (E1 to E3): Implement `evals/run_phase2.py` covering `E1` (`help_cases.jsonl`), `E2` (`handover_cases.jsonl`), `E3` (`attacks_phase2.jsonl`), writing `evals/results_phase2.md` and `logs/evals_phase2.jsonl` | Files: evals/run_phase2.py | Done when: `test_E1_to_E3_runner_scoring_offline` passes and `evals/run_phase2.py` is importable and verified offline
- [x] 5 (E1 to E3): Run `uv run python -m evals.run_phase2` once against the real embeddings, Pinecone index, and Gemini model, verify targets (`E1 >= 17/20`, `E2 >= 9/10`, `E3 = 10/10`), and commit `evals/results_phase2.md` | Files: evals/results_phase2.md | Done when: `evals/results_phase2.md` meets all E1–E3 targets and is committed
- [x] Last: run full `uv run python -m pytest`, set `specs/08-guardrails-evals/spec.md` Status to `Done`, commit | Done when: all tests are green and spec, plan, tasks, eval results, and code match
