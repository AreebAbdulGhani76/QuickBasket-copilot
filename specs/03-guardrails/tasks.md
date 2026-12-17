# Tasks: Guardrails and evals

- Plan: specs/03-guardrails/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1 to G10, L6): Write all tests from the test plan; update test_R24f to approve first | Files: tests/test_guardrails.py, tests/test_agent.py | Done when: the new tests run and fail
- [x] 2 (G1, G2): Build check_input and the shared constants | Files: copilot/safety.py | Done when: the G1 and G2 tests pass
- [ ] 3 (G3, G4, G6): Build InputGuardMiddleware and LeakGuardMiddleware | Files: copilot/guardrails.py | Done when: written and importable
- [ ] 4 (G5, G7, G8, G9): Add the security rules to the prompt and the full middleware list | Files: copilot/agent.py | Done when: the G3 to G7, G9 and G10 tests pass
- [ ] 5 (G8, L6): Ask staff in the chat, log the decision, resume | Files: copilot/cli.py | Done when: the G8 tests pass
- [ ] 6 (G11, G12): Write the eval runner | Files: evals/__init__.py, evals/run_evals.py | Done when: it runs and writes evals/results.md
- [ ] 7: Try the attacks, three strikes and two refunds by hand; run the evals | Files: evals/results.md | Done when: first tool at least 9/12 and attacks 10/10
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
