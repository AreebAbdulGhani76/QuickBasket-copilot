# Tasks: Help center knowledge base

- Plan: specs/04-knowledge-base/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (K1 to K8): Write all offline unit tests from the test plan (red) | Files: tests/test_knowledge.py | Done when: all 15 tests in `tests/test_knowledge.py` run and fail because `copilot/knowledge.py` does not exist yet
- [x] 2 (K1, K2): Implement `load_help_pages` and `split_pages` | Files: copilot/knowledge.py | Done when: `test_K1a`, `test_K1b`, `test_K2a`, `test_K2b`, `test_K2c` pass
- [x] 3 (K3, K4, K5): Implement `build_index` for Pinecone (idempotent namespace clear, index creation if missing, batch upsert) | Files: copilot/knowledge.py | Done when: `test_K3a`, `test_K4a`, `test_K5a`, `test_K5b` pass
- [ ] 4 (K6, K7, K8): Implement `HelpSearch` and `HelpSearch.search` with top-3, `min_score` cutoff, and graceful error handling | Files: copilot/knowledge.py | Done when: all tests in `tests/test_knowledge.py` pass
- [ ] 5 (K5): Add `rebuild-index` subcommand to `copilot/cli.py` and verify by hand against live Pinecone (`Try it` queries) | Files: copilot/cli.py | Done when: `rebuild-index` runs twice with identical counts (20 pages, 53 chunks) and the "Try it" searches match Part 5
- [ ] Last: run full `pytest`, verify Phase 1 + Phase 2 tests pass, set `specs/04-knowledge-base/spec.md` Status to `Done`, commit | Done when: all tests are green and spec, plan, tasks, and code match
