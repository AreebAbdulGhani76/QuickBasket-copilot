# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (rules R24 to R29, L1 to L8)
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers wait hours for simple answers. Staff need a copilot they can chat with in the terminal that answers from real store data (Feature 1), remembers the chat, never crashes, and keeps a log of everything so the team can see what happened, spot attacks and count refunds, without storing personal data.

## 2. User stories
- As a support staff member, I want to ask the copilot about a customer's order in plain words, so that I get the real status without searching myself.
- As a support staff member, I want the copilot to remember what we said earlier in the same chat, so that "any news?" works after "QB-1017".
- As a support staff member, I want to start a new chat for the next customer, so that nothing from the last customer leaks in.
- As a team lead, I want a log of every message, tool call and error, and a summary of the numbers, so that I can check the copilot's work.

## 3. Rules
- R24: The copilot has exactly 5 tools: get_order (R1 to R4), find_products (R6), check_refund (R7 to R13), issue_refund (R14), create_ticket (R15 to R17). Each uses the store rule of the same name. (Staff approval for issue_refund comes in Feature 3, G8.)
- R25: The copilot's instructions include the store policies and how to behave: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem. They also include today's store date.
- R26: It remembers earlier messages in the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff chat with it in the terminal. While it works, it shows which tools it is using. The reply appears only at the end of the run (so that Feature 3's safety checks can run first). `new` starts a new chat; `exit` ends.
- R28: If a tool breaks, the copilot apologises, offers a ticket, and the chat continues. It never crashes.
- R29: The AI model is chosen in the settings, never written in the code. The API key is never in the code.
- L1: Everything goes into one log file, one JSON line per event.
- L2: Every line has the time, a level (INFO, WARNING, ERROR), the event name and the chat's ID.
- L3: Events: message_in, message_out, tool_call, approval (INFO); guardrail_blocked, prompt_leak_blocked, chat_flagged (WARNING); error (ERROR). In this feature we write message_in, message_out, tool_call and error; the others come in Feature 3.
- L4: Personal data is hidden in every line (R5 labels), also inside nested details. The API key is never logged. Message text is cut to at most 500 characters.
- L5: For each tool call we see the tool, its inputs, whether it worked and how long it took (milliseconds).
- L6: Staff decisions (approve or reject, and the reason) are logged. (Written in Feature 3; the summary already counts them.)
- L7: A summary counts: messages in, messages out, tool calls, tool errors, blocked messages (both kinds), refunds approved, refunds rejected, errors.
- L8: Staff can see the summary, and the last few log lines in an easy-to-read form, from the terminal.

## 4. Acceptance criteria
**R24 Tools**
- R24-a: Given the copilot, when we list its tools, then they are exactly get_order, find_products, check_refund, issue_refund, create_ticket.
- R24-b: Given the model asks get_order with order_id "qb1001", when the tool runs, then the model receives order QB-1001 with phone `0300-*****67` (never the full number).
- R24-c: Given the model asks get_order with order_id "QB-9999", when the tool runs, then the model receives "not found".
- R24-d: Given the model asks find_products with query "milk", when the tool runs, then the model receives F-102 Fresh milk, price 260.
- R24-e: Given the model asks check_refund for QB-1003, E-401, damaged, when the tool runs, then the model receives eligible, amount 6,500, and no refund is paid.
- R24-f: Given the model asks issue_refund for QB-1003, E-401, damaged, when the tool runs, then the store has refund RF-0001 for 6,500.
- R24-g: Given the model asks create_ticket "Rider was rude", complaint, normal, when the tool runs, then the store has ticket T-0001.

**R25 Instructions**
- R25-a: Given a chat, when the model is called, then its instructions contain the store policies (for example "Delivery fee is Rs 150"), today's date 2026-12-21, and the behaviour rules (use tools, never invent, check before promising, customer's language, only QuickBasket, ticket when stuck).

**R26 Memory**
- R26-a: Given a chat where the customer said "My order is QB-1017", when the customer then says "any news?" in the same chat, then the model sees both messages.
- R26-b: Given that chat, when a different chat says "any news?", then the model does not see "QB-1017".

**R27 Terminal chat**
- R27-a: Given the model calls get_order and then replies, when staff send a message, then the screen shows "...using get_order" before the reply, and the reply is shown once, after the run.
- R27-b: Given a chat, when staff type `new`, then the next message goes to a new chat ID.

**R28 Broken tool**
- R28-a: Given get_order breaks with an error, when the model calls it, then the chat does not crash, the model receives an apology that offers a ticket, the run ends with the model's reply, and an `error` line and a tool_call line with ok false are logged.

**R29 Model from settings**
- R29-a: Given the copilot code, when we read it, then no model name or key is written in it, and the copilot works with any model passed in (the fake model in tests).

**L1 to L5 Log lines**
- L1-a: Given two events, when we log them, then the file has two lines, each one valid JSON.
- L2-a: Given an event in chat "t-1", when we log it, then the line has time (like 2026-12-21T14:05:09), level, event and thread_id "t-1".
- L3-a: Given a chat with one tool call, when it runs, then the log has message_in, tool_call and message_out, in that order, all with the chat's ID.
- L4-a: Given details with "0300-1234567" inside a nested dict and a list, when we log them, then the line shows [PHONE] and never the number.
- L4-b: Given a message of 800 characters, when we log message_in, then the text has at most 500 characters and chars is 800.
- L4-c: Given the API key is in the environment, when a detail contains it, then the line does not contain the key.
- L5-a: Given the model calls check_refund, when it runs, then the tool_call line has tool "check_refund", the args, ok true and ms as a whole number.

**L7, L8 Summary and last lines**
- L7-a: Given a log with 2 message_in, 1 message_out, 3 tool_call (1 with ok false), 1 guardrail_blocked, 1 prompt_leak_blocked, approvals for issue_refund approve, auto and reject, and 1 error, when we summarise, then we get messages_in 2, messages_out 1, tool_calls 3, tool_errors 1, blocked 2, refunds_approved 2, refunds_rejected 1, errors 1.
- L7-b: Given no log file, when we summarise, then every count is 0.
- L8-a: Given a log with 30 lines, when staff ask for the last 20, then 20 easy-to-read lines are shown (time, level, event, short chat ID, details).

## 5. Edge cases
- A model error (like a 429 "too many requests") during a chat: the chat shows a short apology, logs `error`, and waits for the next message.
- An empty line typed in the chat: nothing is sent.
- A log line with no chat (like the summary command): no thread_id key.
- A tool that refuses (like a refused refund) still "worked": ok is true; only a broken tool gives ok false.

## 6. Not included
- Guardrails, blocking, personal data hidden before the model, staff approval and limits (Feature 3).
- Saving chats after the program closes.
- Word-by-word streaming of the reply.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is a refused refund a "tool error"? | No. The tool worked and gave an answer. Tool errors are tools that broke (L7, our reading). |
| Which text does message_out log? | The final reply the staff see. |
| Should the log show the tool's full result? | No: tool, inputs, ok and time only (L5). Keeps the log small and private. |

## 8. Change log
- v1 (2026-12-21): first version
