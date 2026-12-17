# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (R24 to R29, L1 to L8): Write all tests from the test plan | Files: tests/test_agent.py, tests/test_logs.py | Done when: the tests run and fail (the code does not exist yet)
- [x] 2 (L1, L2, L4, L7, L8): Build log_event, summarize_logs and format_last_lines | Files: copilot/logs.py | Done when: test_L1a, L2a, L4a-c, L7a-b, L8a pass
- [ ] 3 (R24, R25, R26, R29): Build the system prompt, the 5 tools and build_agent with memory | Files: copilot/agent.py, copilot/store.py | Done when: the R24 to R26 and R29 tests pass
- [ ] 4 (L3, L5, R28): Build LogMiddleware and the tool error handling | Files: copilot/logs.py, copilot/agent.py | Done when: test_L3a, L5a and R28a pass
- [ ] 5 (R27, L8): Build the chat, logs and logs --last commands | Files: copilot/cli.py | Done when: the R27 tests pass
- [ ] 6: Try the 5-message chat and the logs by hand with the real model | Files: none | Done when: the chat behaves as listed in the assignment and the log has no phone number
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green
