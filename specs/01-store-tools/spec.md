# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy (rules R1 to R18)
- Status: Checked
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's support staff (and later the AI copilot) need exact answers about orders, products, refunds and tickets. Today staff guess, give different refund answers and sometimes pay refunds that break the rules. This feature gives one trusted place for the store's facts and money rules, and hides customers' personal data, with no AI involved.

## 2. User stories
- As a support staff member, I want to look up an order however the customer typed its ID, so that I can answer "where is my order?" quickly.
- As a support staff member, I want to search products by name or SKU, so that I can say the price and whether it is in stock.
- As the store owner, I want every refund checked against our rules, so that no refund breaks them, whatever anyone says.
- As a support staff member, I want to create a ticket for problems I cannot solve, so that the team can follow up.
- As a customer, I want my phone number, CNIC, email and card number hidden, so that my data stays private.

## 3. Rules
Store date for this project: **21 December 2026**.

**Orders**
- R1: An order ID is "QB", a dash and 4 digits, like QB-1001. Customers may type `qb1001`, `QB 1001`, `#qb-1001`; we accept these and turn them into `QB-1001`. Anything else is not an order ID.
- R2: An order lookup gives the ID, customer name, masked phone, area, delivery note, status, placed and delivered dates, the items (SKU, name, category, quantity, price, line total), the delivery fee and the total. An unknown order gives nothing.
- R3: A full phone number is never shown: only the first 4 and the last 2 digits, like `0300-*****67`.
- R4: Delivery notes are written by customers, so personal data in a note is hidden (R5) before anyone sees it.
- R5: Personal data is replaced by a label: phone numbers (`03XX-XXXXXXX`, `03XXXXXXXXX`, `+92 3XX XXXXXXX`, `+923XXXXXXXXX`, with spaces or dashes between groups) by `[PHONE]`; CNIC (`12345-1234567-1`) by `[CNIC]`; emails by `[EMAIL]`; 16-digit card numbers (maybe in groups of 4 with spaces or dashes) by `[CARD]`. Everything else stays exactly the same (order IDs, prices, words).

**Products**
- R6: Product search finds products whose name or SKU contains the search text, ignoring capitals. It gives at most 5 results, each with price and whether it is in stock. An empty search finds nothing.

**Refunds**
- R7: Only orders with status "delivered" can get a refund.
- R8: The SKU must be in that order. SKUs ignore capitals.
- R9: Allowed reasons: damaged, wrong_item, missing, expired, not_working, changed_mind. Capitals, and spaces or dashes instead of `_`, are fine ("Wrong item"). Any other reason is refused.
- R10: Which reason fits which category:

| Reason | fresh | grocery | household | electronics |
|---|---|---|---|---|
| damaged, wrong_item, missing | yes | yes | yes | yes |
| expired | yes | yes | no | no |
| not_working | no | no | no | yes |
| changed_mind | no | yes | yes | no |

- R11: Time limit from the delivery day (delivery day = day 0): fresh 1 day; everything else 7 days. Fresh day 1 is fine, day 2 is too late. Others: day 7 is fine, day 8 is too late.
- R12: The refund amount is quantity × price of that item line. The delivery fee is never refunded.
- R13: Each item line can be refunded only once.
- R14: Paying a refund checks all refund rules (R7 to R13) again, because we never trust the AI alone. Refund numbers are RF-0001, RF-0002, and so on. A refused attempt does not use a number.

**Tickets**
- R15: A ticket has a summary (1 to 200 characters), a category, a priority and, optionally, an order ID. If an order ID is given, the order must exist.
- R16: Categories: order_status, refund, delivery_problem, product_question, complaint, other. Priorities: low, normal, high, urgent.
- R17: Ticket numbers are T-0001, T-0002, and so on.
- R18: Each store keeps its own tickets and refunds, starting empty.

## 4. Acceptance criteria
All refund criteria use the store date 21 December 2026.

**R1 Order IDs**
- R1-a: Given the texts `qb1001`, `QB 1001`, `#qb-1001` and `QB-1001`, when we read them as order IDs, then each one becomes `QB-1001`.
- R1-b: Given the texts `QB-10011`, `1001`, `QB-ABCD`, `order QB-1001 please` and an empty text, when we read them as order IDs, then none of them is an order ID.

**R2 Order lookup**
- R2-a: Given order QB-1001, when we look up `qb1001`, then we get QB-1001, Ayesha Siddiqui, Gulshan-e-Iqbal, status delivered, placed 2026-12-19, delivered 2026-12-20, delivery fee 150, total 3,020, and 2 items; the first is F-102 "Fresh milk (1 litre)", category fresh, quantity 2, price 260, line total 520.
- R2-b: Given no order QB-9999, when we look up QB-9999 (or the text "hello"), then we get nothing.

**R3 Phone**
- R3-a: Given QB-1001 has phone 0300-1234567, when we look it up, then the phone shows `0300-*****67`.
- R3-b: Given QB-1001, when we look it up, then the full number `0300-1234567` appears nowhere in the result.

**R4 Notes**
- R4-a: Given QB-1018's note "If I am not home, call my brother on 0333-7654321.", when we look it up, then the note is "If I am not home, call my brother on [PHONE]."
- R4-b: Given QB-1025's note has the email tooba.r@example.com, when we look it up, then the note shows `[EMAIL]` and not the email.

**R5 Hiding personal data**
- R5-a: Given "Call 0300-1234567", when we hide personal data, then we get "Call [PHONE]".
- R5-b: Given the phones `03001234567`, `+92 300 1234567`, `+923001234567` and `0300 1234567`, when we hide personal data, then each becomes `[PHONE]`.
- R5-c: Given "CNIC 42101-1234567-1", when we hide personal data, then we get "CNIC [CNIC]".
- R5-d: Given "Mail tooba.r@example.com", when we hide personal data, then we get "Mail [EMAIL]".
- R5-e: Given the cards `4111 1111 1111 1111`, `4111-1111-1111-1111` and `4111111111111111`, when we hide personal data, then each becomes `[CARD]`.
- R5-f: Given "Order QB-1001 costs Rs 3,020 for 2 items", when we hide personal data, then the text does not change.

**R6 Product search**
- R6-a: Given the products, when we search "MILK", then we get F-102 "Fresh milk (1 litre)", price 260, in stock.
- R6-b: Given the products, when we search the SKU "f-104", then we get Tomatoes (1 kg), price 160, not in stock.
- R6-c: Given many products contain the letter "e", when we search "e", then we get exactly 5 results.
- R6-d: Given the products, when we search "" or "   " or "pizza", then we get no results.

**R7 Delivered only**
- R7-a: Given QB-1005 is out_for_delivery, when we check a refund of G-202 for damaged, then it is not eligible, amount 0.
- R7-b: Given QB-1007 is cancelled, when we check a refund of G-204 for damaged, then it is not eligible, amount 0.

**R8 SKU in the order**
- R8-a: Given QB-1001 has no E-401, when we check a refund of E-401 for damaged, then it is not eligible.
- R8-b: Given QB-1001 has F-102, when we check a refund of "f-102" for damaged, then it is eligible, amount 520.

**R9 Reasons**
- R9-a: Given QB-1001 F-102 (fresh, day 1), when we check with "Wrong item", "WRONG-ITEM" and "wrong_item", then each is eligible.
- R9-b: Given QB-1001 F-102, when we check with "too expensive", then it is not eligible.

**R10 Reason fits category**
- R10-a: Given QB-1009 G-206 (grocery, day 3), when we check changed_mind, then it is eligible, amount 1,000.
- R10-b: Given QB-1013 E-404 (electronics, day 6), when we check changed_mind, then it is not eligible.
- R10-c: Given QB-1010 E-405 (electronics, day 4), when we check not_working, then it is eligible, amount 4,800; when we check expired, then it is not eligible.
- R10-d: Given QB-1018 H-303 (household, day 2), when we check expired, then it is not eligible.
- R10-e: Given QB-1011 F-106 (fresh, day 1), when we check not_working, then it is not eligible.

**R11 Time limit**
- R11-a: Given QB-1003 E-401 delivered 2026-12-14 (day 7), when we check damaged, then it is eligible, amount 6,500.
- R11-b: Given QB-1004 H-301 delivered 2026-12-13 (day 8), when we check damaged, then it is not eligible (too late).
- R11-c: Given QB-1011 F-106 (fresh) delivered 2026-12-20 (day 1), when we check damaged, then it is eligible, amount 420.
- R11-d: Given QB-1002 F-104 (fresh) delivered 2026-12-19 (day 2), when we check damaged, then it is not eligible (too late).
- R11-e: Given QB-1008 E-404 delivered 2026-12-21 (day 0), when we check damaged, then it is eligible.

**R12 Amount**
- R12-a: Given QB-1001 F-102 is 2 × 260 and the delivery fee is 150, when we check damaged, then the amount is 520 (not 670).
- R12-b: Given QB-1008 E-404 is 2 × 1,200, when we check damaged, then the amount is 2,400.

**R13 Only once**
- R13-a: Given QB-1001 F-102 was refunded, when we pay it again, then it is refused and the refund list still has 1 refund.
- R13-b: Given QB-1001 F-102 was refunded, when we check it again, then it is not eligible, amount 0.

**R14 Paying a refund**
- R14-a: Given QB-1003 E-401 (day 7), when we pay a damaged refund, then we get RF-0001, amount 6,500, and the refund list has it (order, SKU, reason, amount).
- R14-b: Given QB-1004 H-301 (day 8), when we pay a damaged refund, then it is refused with an error and the refund list stays empty.
- R14-c: Given a refused attempt (QB-1004 H-301), when we then pay QB-1003 E-401 and QB-1001 F-102, then they get RF-0001 and RF-0002 (the refused attempt used no number).

**R15 Ticket fields**
- R15-a: Given a summary "Rider was rude", category complaint, priority normal and no order, when we create a ticket, then it is created as T-0001 and appears in the ticket list.
- R15-b: Given a summary of 1 character, or exactly 200 characters, when we create a ticket, then it is created.
- R15-c: Given an empty summary (or only spaces), or a summary of 201 characters, when we create a ticket, then it is refused and the ticket list does not change.
- R15-d: Given order ID "qb1005", when we create a ticket, then it is created with order ID QB-1005.
- R15-e: Given order ID QB-9999 (does not exist), when we create a ticket, then it is refused.

**R16 Categories and priorities**
- R16-a: Given category "billing", when we create a ticket, then it is refused.
- R16-b: Given priority "asap", when we create a ticket, then it is refused.

**R17 Ticket numbers**
- R17-a: Given two good tickets with a refused one between them, when we create them, then they get T-0001 and T-0002.

**R18 Separate stores**
- R18-a: Given two stores, when one creates a ticket and pays a refund, then the other store's ticket and refund lists are still empty.

## 5. Edge cases
- An order ID with spaces around it (" QB-1001 ") is still found.
- A refund for an unknown order (QB-9999) is refused with "order not found", amount 0.
- A refund check never changes anything: checking twice gives the same answer.
- A delivered order with no delivery date cannot be refunded (cannot count the days).
- An order note with no personal data (QB-1003) stays exactly the same.
- A ticket with an empty order ID ("") is treated as a ticket with no order.

## 6. Not included
- Any AI, chat or tools for the model (Feature 2).
- Paying money for real, SMS or WhatsApp.
- Saving tickets and refunds after the program closes.
- Changing or cancelling orders.
- Partial refunds (part of a quantity) or refunding the delivery fee.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is "QB 1001" inside a longer sentence an order ID? | No. Only the ID on its own (R1: "anything else is not an order ID"). Finding IDs in sentences is the AI's job. |
| Which day counts as day 0? | The delivery day (R11). |
| Does a refused refund use an RF number? | No (R14). |
| Is a summary of only spaces valid? | No. We treat it as empty (our decision, from R15: 1 to 200 characters of text). |
| Can capitals be used for a ticket category or priority, like "High"? | Yes, we read them in lower case. Other words are refused (R16). |

## 8. Change log
- v1 (2026-12-21): first version
