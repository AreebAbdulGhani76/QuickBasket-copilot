# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
`copilot/logs.py` writes JSON Lines with `log_event` (masks every string with `mask_pii`, hides the API key, cuts text) and counts them with `summarize_logs`. It also holds `LogMiddleware`, a custom LangChain 1.x middleware: `before_agent` logs message_in, `after_agent` logs message_out, `wrap_tool_call` times every tool call and logs tool_call. `copilot/agent.py` builds the agent with `create_agent`: the 5 tools are made inside `build_agent` as closures over the store passed in (no globals), the system prompt is built from `data/policies.md`, the R25 rules and the store date, and an in-memory checkpointer gives memory per thread_id. Broken tools are caught by LangChain's `ToolErrorMiddleware` (R28). `copilot/cli.py` runs the chat, `logs` and `logs --last N`. No file except `config.py` makes a model.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | log_event, summarize_logs, format_last_lines, LogMiddleware |
| copilot/agent.py | new | TOOL_NAMES, build_system_prompt, build_agent with 5 tools |
| copilot/cli.py | new | `chat`, `logs`, `logs --last N`; run_turn shows tool steps, then the reply |
| copilot/store.py | changed | keeps `data_dir` on the store (to read policies.md from the same folder) |
| tests/test_agent.py | new | R24 to R29 |
| tests/test_logs.py | new | L1 to L8 |

## 3. Data
One log line (logs/copilot.jsonl):
```
{"time": "2026-12-21T14:05:09", "level": "INFO", "event": "tool_call", "thread_id": "3f2a...",
 "tool": "get_order", "args": {"order_id": "qb1005"}, "ok": true, "ms": 4}
```
Run config for memory: `{"configurable": {"thread_id": "<uuid4>"}}`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| log_event(path, event, level="INFO", **fields) | file, event, level, details | the dict written (time, level, event, then details); masks nested strings, hides the API key, cuts `text` to 500 (200 for guardrail_blocked); makes the folder | L1, L2, L4 |
| summarize_logs(path) | file | dict: messages_in, messages_out, tool_calls, tool_errors, blocked, refunds_approved, refunds_rejected, errors; zeros if no file | L7 |
| format_last_lines(path, n) | file, n | list of easy-to-read lines: time, level, event, first 8 chars of thread_id, short details | L8 |
| LogMiddleware(log_path) | log file | before_agent: message_in (text, chars); after_agent: message_out; wrap_tool_call: tool_call (tool, args, ok, ms); thread_id from the run config | L3, L5 |
| build_system_prompt(store) | store | instructions: role, R25 rules, policies.md text, store date | R25 |
| build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl") | model, store | agent from create_agent with the 5 tools, prompt, LogMiddleware, ToolErrorMiddleware, InMemorySaver when none given | R24 to R29 |
| tools (inside build_agent) | exact inputs of TECH-REQUIREMENTS section 5 | JSON text of the store result; get_order gives "not found" | R24 |
| on_tool_error (inside build_agent) | exception, request | apology that offers a ticket; logs `error` (where = tool name) | R28 |
| run_turn(agent, thread_id, text, log_path, out) | one message | streams updates, prints "...using <tool>", then prints the final reply once; on a model error prints an apology and logs `error` | R27, R28 |
| main(argv) | command line | `chat`, `logs`, `logs --last N` | R27, L8 |

**Middleware order** (list order in create_agent): `LogMiddleware`, then `ToolErrorMiddleware`. The first in the list is the outermost around a tool call, so LogMiddleware sees the error ToolMessage that ToolErrorMiddleware makes (`status="error"`) and logs ok false. before_agent hooks run in list order; after_agent hooks run in reverse order. Feature 3 adds the guardrail middleware in front.

## 5. Screens
```
QuickBasket copilot. Type 'new' for a new chat, 'exit' to stop.
[chat 3f2a9c1e]
you> Where is my order qb1005?
  ...using get_order
copilot> Your order QB-1005 is out for delivery ...
you> new
[chat 81b0d4aa]
```
`logs` prints the summary as `name: number` lines; `logs --last 20` prints one short line per event.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| test_R24a_exactly_five_tools | R24-a | tests/test_agent.py |
| test_R24b_get_order_masks_phone | R24-b | tests/test_agent.py |
| test_R24c_get_order_unknown_says_not_found | R24-c | tests/test_agent.py |
| test_R24d_find_products | R24-d | tests/test_agent.py |
| test_R24e_check_refund_pays_nothing | R24-e | tests/test_agent.py |
| test_R24f_issue_refund_pays | R24-f | tests/test_agent.py |
| test_R24g_create_ticket | R24-g | tests/test_agent.py |
| test_R25a_instructions_have_policies_date_and_rules | R25-a | tests/test_agent.py |
| test_R26a_same_thread_remembers | R26-a | tests/test_agent.py |
| test_R26b_other_thread_shares_nothing | R26-b | tests/test_agent.py |
| test_R27a_tool_steps_then_reply_once | R27-a | tests/test_agent.py |
| test_R27b_new_gives_new_thread | R27-b | tests/test_agent.py |
| test_R28a_broken_tool_does_not_crash | R28-a | tests/test_agent.py |
| test_R29a_no_model_or_key_in_code | R29-a | tests/test_agent.py |
| test_L1a_one_json_line_per_event | L1-a | tests/test_logs.py |
| test_L2a_line_has_time_level_event_thread | L2-a | tests/test_logs.py |
| test_L3a_chat_logs_in_tool_out_in_order | L3-a | tests/test_logs.py |
| test_L4a_nested_personal_data_masked | L4-a | tests/test_logs.py |
| test_L4b_text_cut_to_500 | L4-b | tests/test_logs.py |
| test_L4c_api_key_never_logged | L4-c | tests/test_logs.py |
| test_L5a_tool_call_has_tool_args_ok_ms | L5-a | tests/test_logs.py |
| test_L7a_summary_counts | L7-a | tests/test_logs.py |
| test_L7b_missing_file_gives_zeros | L7-b | tests/test_logs.py |
| test_L8a_last_20_lines | L8-a | tests/test_logs.py |

## 7. Risks
- The model invents order facts instead of calling a tool: the prompt says so, and evals (Feature 3) measure the first tool.
- Gemini 3 needs its hidden "thought signatures" kept on tool-call messages: we never rebuild model messages in this feature.
- Free tier 429 errors: the rate limiter in config.py, and run_turn catches model errors so the chat does not crash.
- Logging personal data by mistake: log_event masks every string, also nested; L4 tests check it.
