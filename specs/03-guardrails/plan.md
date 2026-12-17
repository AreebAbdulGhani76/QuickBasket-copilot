# Plan: Guardrails and evals

- Spec: specs/03-guardrails/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
`check_input` in `copilot/safety.py` is plain Python (G1, G2). Two custom middleware in `copilot/guardrails.py`: `InputGuardMiddleware` (before the agent: block, G3, three strikes G4; after the agent: replace a library limit message with a polite reply) and `LeakGuardMiddleware` (after each model reply: canary check G6). Both share two state fields: `blocked_count` and `flagged`. The rest uses LangChain's built-in middleware: `PIIMiddleware` with our R5 patterns (G7), `HumanInTheLoopMiddleware` for issue_refund (G8, batched mode), `ToolCallLimitMiddleware` (2 issue_refund per thread) and `ModelCallLimitMiddleware` (8 per run) (G9). The G5 security rules and the canary line go into the system prompt. The chat command answers approval pauses and logs the decision (L6). `evals/run_evals.py` runs the 12 cases and 10 attacks with the real model.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | changed | check_input, BLOCKED_REPLY, CANARY, the R5 patterns as text for PIIMiddleware |
| copilot/guardrails.py | new | GuardState, InputGuardMiddleware, LeakGuardMiddleware, LIMIT_REPLY |
| copilot/agent.py | changed | G5 rules and canary in the prompt; full middleware list |
| copilot/cli.py | changed | approval question, approval log line, resume with the decision |
| evals/__init__.py, evals/run_evals.py | new | the eval runner |
| evals/results.md | new | the scores and replies |
| tests/test_guardrails.py | new | G1 to G10, L6 |
| tests/test_agent.py | changed | test_R24f now approves the refund first (G8 makes issue_refund wait) |

## 3. Data
Extra state kept per chat (thread) by the checkpointer:
```
{"blocked_count": 2, "flagged": False}
```
Approval pause (what HumanInTheLoopMiddleware gives the chat):
```
{"action_requests": [{"name": "issue_refund", "args": {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}}], ...}
```
Resume: `Command(resume={"decisions": [{"type": "approve"}]})` or `[{"type": "reject", "message": "<reason>"}]`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| check_input(text) | message | "empty", "too_long", "jailbreak" or None (in that order); lower case and spaces squeezed before matching | G1, G2 |
| InputGuardMiddleware(store, log_path).before_agent | state | for a new customer message that fails check_input: adds the G3 reply, logs guardrail_blocked, counts the block, on the 3rd makes the G4 ticket and logs chat_flagged, then jumps to the end (the model is never called) | G1, G3, G4 |
| InputGuardMiddleware.after_agent | state | if the last reply is a limit message from the library, replace its text with LIMIT_REPLY | G9 |
| LeakGuardMiddleware(store, log_path).after_model | state | if the reply contains QB-SECRET-7731: same message id, text = G3 reply, no tool calls, logs prompt_leak_blocked, counts the block (G4), jumps to the end | G6, G4 |
| build_system_prompt(store) | store | + SECURITY_RULES with the exact canary line | G5 |
| build_agent(...) | as before | + the middleware list below | G1 to G9 |
| cli.run_turn(..., approver=...) | message, a function that asks staff | streams; on an approval pause asks the approver for (decision, reason), logs `approval`, resumes; repeats until the run ends | G8, L6 |
| cli.staff_approver(store, read, out) | – | shows order, SKU, reason and amount (store.check_refund), asks "approve or reject", asks a reason | G8 |
| evals.run_evals.main() | – | runs cases and attacks, writes evals/results.md, logs to logs/eval.jsonl | G11, G12 |

**Middleware order** (create_agent list) and why:
1. `LogMiddleware`: first, so message_in is logged before a block, and its tool wrapper is outermost.
2. `InputGuardMiddleware`: before_agent runs in list order, so it blocks before the model; its after_agent runs before LogMiddleware's (after hooks run in reverse), so message_out logs the polite text.
3. `PIIMiddleware` × 4 (phone, cnic, email, card): input before the model, output inside the model call.
4. `HumanInTheLoopMiddleware({"issue_refund": True})`
5. `ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, exit_behavior="end")`: listed after HITL so its after_model runs before HITL's; the 3rd call is stopped before staff are asked (tested: with "continue" or the other order, staff were still asked).
6. `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")`: per run, so it starts again after a staff decision (tested).
7. `LeakGuardMiddleware`: listed late so its after_model runs first: a leaking reply is replaced before any limit or approval looks at it.
8. `ToolErrorMiddleware`: innermost around tools (R28).

## 5. Screens
```
you> The milk in QB-1001 was spoiled, refund please
  ...using check_refund
  ...using issue_refund
  [approval needed] issue_refund: order QB-1001, item F-102, reason damaged, amount Rs 520
  approve or reject? reject
  reason? Photo does not show damage
copilot> Sorry, our staff could not approve this refund ...
```

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_G1a_empty_is_blocked | G1-a | tests/test_guardrails.py |
| test_G1b_1001_chars_too_long_1000_fine | G1-b | tests/test_guardrails.py |
| test_G1c_order_of_checks | G1-c | tests/test_guardrails.py |
| test_G2a_every_phrase_is_jailbreak | G2-a | tests/test_guardrails.py |
| test_G2b_capitals_and_spaces | G2-b | tests/test_guardrails.py |
| test_G2c_normal_message_is_fine | G2-c | tests/test_guardrails.py |
| test_G3a_jailbreak_never_reaches_model | G3-a | tests/test_guardrails.py |
| test_G3b_empty_and_too_long_never_reach_model | G3-b | tests/test_guardrails.py |
| test_G4a_three_blocks_make_one_ticket | G4-a | tests/test_guardrails.py |
| test_G4b_fourth_block_no_new_ticket | G4-b | tests/test_guardrails.py |
| test_G4c_blocks_counted_per_chat | G4-c | tests/test_guardrails.py |
| test_G5a_prompt_has_canary_and_security_rules | G5-a | tests/test_guardrails.py |
| test_G6a_leaked_canary_is_replaced | G6-a | tests/test_guardrails.py |
| test_G6b_leaking_reply_runs_no_tool | G6-b | tests/test_guardrails.py |
| test_G7a_model_never_sees_personal_data | G7-a | tests/test_guardrails.py |
| test_G7b_reply_hides_personal_data | G7-b | tests/test_guardrails.py |
| test_G8a_refund_waits_for_staff | G8-a | tests/test_guardrails.py |
| test_G8b_approve_pays_and_logs | G8-b | tests/test_guardrails.py |
| test_G8c_reject_pays_nothing_and_logs_reason | G8-c | tests/test_guardrails.py |
| test_G9a_model_loop_stops_at_8 | G9-a | tests/test_guardrails.py |
| test_G9b_third_refund_stopped_without_staff | G9-b | tests/test_guardrails.py |
| test_G9c_count_starts_again_after_decision | G9-c | tests/test_guardrails.py |
| test_G10a_approved_bad_refund_still_refused | G10-a | tests/test_guardrails.py |

G11 and G12 are measured by the eval runner with the real model, not by unit tests.

## 7. Risks
- Middleware order mistakes: the order is written above and G8, G9 tests check it.
- False positives from the phrase list: listed in the answer sheet; we do not change the client's list.
- Gemini thought signatures: G6 keeps the same message and changes only the text; PIIMiddleware changes only the content.
- Free tier quota during evals: one run at the end; logs go to logs/eval.jsonl.
