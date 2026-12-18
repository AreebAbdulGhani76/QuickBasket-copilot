# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs (rules R24 to R29, L1 to L8)
- Status: Done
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
- R24: Copilot ke paas bilkul 5 tools hone chahiye:
1. get_order (R1 se R4 tak ke rules)
2. find_products (R6)
3. check_refund (R7 se R13 tak ke rules)
4. issue_refund (R14)
5. create_ticket (R15 se R17 tak ke rules)
  Har tool apne naam ke mutabiq store ke rules follow karega.

issue_refund ke liye staff approval Feature 3 mein add ki jayegi (G8).

- R25: Copilot ki instructions mein store ki policies aur uske behaviour ke rules include hone chahiye:
- Har order ki information ke liye tools use kare aur kabhi bhi khud se koi information invent na kare.
- Refund ka wada karne se pehle refund check kare.
- Customer ki language mein reply kare (English, Urdu ya Roman Urdu).
- Sirf QuickBasket ke baare mein baat kare.
- Agar woh kisi problem ko solve nahi kar sakta, to ticket create kare.
Copilot ki instructions mein aaj ki store date bhi include honi chahiye.

- R26: Copilot ko same chat ke pehle bheje gaye messages yaad rehne chahiye. Different chats ek doosre ki koi information share nahi karengi. Staff kisi bhi waqt new chat start kar sakte hain.

- R27: Staff terminal mein Copilot ke saath chat karenge. Jab Copilot kaam kar raha ho, to screen par show hona chahiye ke woh kaun se tools use kar raha hai.

  Copilot ka reply sirf run complete hone ke baad show hoga, taake Feature 3 ke safety checks pehle run ho sakein.
- new command se new chat start hogi.
- exit command se chat end ho jayegi.

- R28: Agar koi tool kaam karna band kar de ya error de, to Copilot maafi mangega, ticket create karne ki offer dega aur chat continue rakhega.

Tool error ki wajah se application kabhi crash nahi honi chahiye.

- R29: AI model ka selection settings mein kiya jayega. Model ka naam kabhi bhi code mein directly nahi likha jayega. API key bhi kabhi code mein nahi honi chahiye.

- L1: Har event ki logging ek hi log file mein honi chahiye. Har event ke liye JSON ki ek separate line hogi.

- L2: Har log line mein ye information honi chahiye:
- Time
- Level (INFO, WARNING, ERROR)
- Event ka naam
- Chat ki ID

- L3: Events ki categories aur unke levels ye hain:
- message_in — INFO
- message_out — INFO
- tool_call — INFO
- approval — INFO
- guardrail_blocked — WARNING
- prompt_leak_blocked — WARNING
- chat_flagged — WARNING
- error — ERROR
  Is feature mein hum sirf ye events log karenge:
- message_in
- message_out
- tool_call
- error
  Baqi events Feature 3 mein add kiye jayenge.

- L4: Har log line mein personal information hide honi chahiye. Iske liye R5 wale labels use kiye jayenge. Ye rule nested details ke andar bhi apply hoga.

API key kabhi bhi log nahi honi chahiye.

Message ke text ki maximum length 500 characters hogi. Agar message isse bara ho, to usay 500 characters tak cut kar diya jayega.

- L5: Har tool call ke liye ye information log mein available honi chahiye:
- Kaunsa tool use hua.
- Tool ko kya inputs diye gaye.
- Tool successfully chala ya nahi.
- Tool execute hone mein kitna time laga (milliseconds mein).

- L6: Staff ke decisions bhi log honge. Ismein ye information include hogi:
- Staff ne approve kiya ya reject.
- Approval ya rejection ki wajah kya thi.
  Ye functionality Feature 3 mein implement hogi, lekin iska summary mein count pehle se include hoga.

- L7: Log summary mein ye tamam counts show hone chahiye:
- Messages received.
- Messages sent.
- Tool calls.
- Tool errors.
- Blocked messages (dono types).
- Approved refunds.
- Rejected refunds.
- Errors.

- L8: Staff terminal se log summary dekh sakte hon aur log file ki aakhri kuch lines bhi ek easy-to-read format mein dekh sakte hon.

## 4. Acceptance criteria
**R24 Tools**
- R24-a: Agar Copilot mojood hai aur hum uske tools ki list check karte hain, to usmein exactly ye 5 tools hone chahiye:

get_order, find_products, check_refund, issue_refund, create_ticket.

  Inke ilawa koi doosra tool nahi hona chahiye.

- R24-b: Agar model get_order tool ko order_id ke saath call karta hai aur order ID "qb1001" deta hai, to jab tool execute ho, model ko order QB-1001 ki information milni chahiye.

  Phone number masked hona chahiye:

0300-*****67

  Full phone number model ko kabhi nahi milna chahiye.

- R24-c: Agar model get_order tool ko order_id "QB-9999" ke saath call karta hai aur yeh order exist nahi karta, to model ko "not found" result milna chahiye.

- R24-d: Agar model find_products tool ko query "milk" ke saath call karta hai, to model ko product F-102 Fresh milk milna chahiye, jiski price 260 hai.

- R24-e: Agar model check_refund tool ko in details ke saath call karta hai:
- Order: QB-1003
- SKU: E-401
- Reason: damaged
  To model ko ye result milna chahiye:
- Eligible: Yes
- Amount: 6,500
  Lekin is process mein refund pay nahi hona chahiye. Sirf eligibility check honi chahiye.

- R24-f: Agar model issue_refund tool ko in details ke saath call karta hai:
- Order: QB-1003
- SKU: E-401
- Reason: damaged
To store mein RF-0001 refund create hona chahiye, jiski amount 6,500 ho.

- R24-g: Agar model create_ticket tool ko in details ke saath call karta hai:
- Summary: "Rider was rude"
- Category: complaint
- Priority: normal
To store mein T-0001 ticket create hona chahiye.

**R25 Instructions**
- R25-a: Agar ek chat mojood hai aur model ko call kiya jata hai, to model ko di jane wali instructions mein ye tamam information honi chahiye:
- Store ki policies, example: "Delivery fee is Rs 150".
- Aaj ki date: 2026-12-21.
- Behaviour ke rules:
  - Har order ki information ke liye tools use karna.
  - Kabhi bhi information khud se invent na karna.
  - Refund ka wada karne se pehle eligibility check karna.
  - Customer ki language mein reply karna.
  - Sirf QuickBasket ke baare mein baat karna.
  - Problem solve na hone par ticket create karna.

**R26 Memory**
- R26-a: Agar ek chat mein customer pehle ye message bhejta hai:

"My order is QB-1017"

Aur uske baad same chat mein customer ye message bhejta hai:

"any news?"

To model ko dono messages ki information available honi chahiye.

Yani model ko pehle wala message bhi yaad rehna chahiye.

- R26-b: Agar isi chat ke baad ek different chat start ki jati hai aur usmein customer "any news?" kehta hai, to model ko pehli chat ka "QB-1017" wala message available nahi hona chahiye.

Yani har chat ki memory separate honi chahiye.

**R27 Terminal chat**
- R27-a: Agar model pehle get_order tool call karta hai aur uske baad apna reply deta hai, to jab staff message send karein, screen par tool use hone ki information reply se pehle show honi chahiye.

  Example:

...using get_order

Copilot ka final reply sirf ek baar show hona chahiye aur woh bhi poora run complete hone ke baad.

- R27-b: Agar ek chat chal rahi hai aur staff terminal mein new type karte hain, to uske baad bheja gaya next message ek new chat ID ke saath associate hona chahiye.

**R28 Broken tool**
- R28-a: Agar get_order tool execute hote waqt error deta hai aur model us tool ko call karta hai, to:
- Chat crash nahi honi chahiye.
- Model ko error ke badle ek apology message milna chahiye, jismein ticket create karne ki offer bhi ho.
- Chat continue rehni chahiye.
- Run ka end model ke final reply ke saath hona chahiye.
- Log file mein ek error event save hona chahiye.
- tool_call event bhi log hona chahiye, jismein ok ki value false ho.
  Yani tool fail hone ke bawajood Copilot ko gracefully handle karna chahiye aur user ko proper response dena chahiye.

**R29 Model from settings**
- R29-a: Agar hum Copilot ka code check karte hain, to usmein kisi bhi AI model ka naam ya API key directly written nahi honi chahiye.Copilot ko settings se jo bhi model diya jaye, uske saath kaam karna chahiye.Ismein tests ke dauran use hone wala fake model bhi shamil hai.

**L1 to L5 Log lines**
- L1-a: Agar hum do events log karte hain, to log file mein exactly do separate lines honi chahiye.

  Har line valid JSON format mein honi chahiye.

L2-a: Agar kisi event ko chat "t-1" mein log kiya jata hai, to uski log line mein ye tamam information honi chahiye:
- Time (example: 2026-12-21T14:05:09)
- Level
- Event
- thread_id: "t-1"
L3-a: Agar ek chat mein ek tool call hoti hai, to jab woh execute hoti hai, log file mein ye events isi sequence mein hone chahiye:
1. message_in
2. tool_call
3. message_out
  In teeno events mein same chat ID honi chahiye.

L4-a: Agar kisi event ki details mein nested dictionary aur list ke andar phone number "0300-1234567" mojood hai, to jab hum usay log karte hain, phone number hide hokar [PHONE] show hona chahiye.

  Full phone number log file mein kahin bhi show nahi hona chahiye.

L4-b: Agar humein 800 characters ka message diya jata hai aur hum usay message_in event ke taur par log karte hain, to:
- Log mein message ka text maximum 500 characters hona chahiye.
- chars field mein original message ki length yani 800 show honi chahiye.
  Yani message truncate ho jayega, lekin original length ka record maintain rahega.

L4-c: Agar API key environment variables mein mojood hai aur kisi event ki details mein woh API key aa jati hai, to log file mein woh key kahin bhi show nahi honi chahiye.

L5-a: Agar model check_refund tool ko call karta hai, to jab tool execute hota hai, tool_call event mein ye information honi chahiye:
- tool: "check_refund"
- args: Tool ko diye gaye inputs.
- ok: true
- ms: Tool execute hone mein lagne wala time, jo milliseconds mein ek whole number hona chahiye.

**L7, L8 Summary and last lines**
- L7-a: Given a log with 2 message_in, 1 message_out, 3 tool_call (1 with ok false), 1 guardrail_blocked, 1 prompt_leak_blocked, approvals for issue_refund approve, auto and reject, and 1 error, when we summarise, then we get messages_in 2, messages_out 1, tool_calls 3, tool_errors 1, blocked 2, refunds_approved 2, refunds_rejected 1, errors 1.

- L7-b: Agar log file exist nahi karti, aur hum summary generate karte hain, to tamam counts 0 hone chahiye.

L8-a: Agar log file mein 30 lines mojood hain aur staff last 20 lines dekhne ki request karte hain, to system ko exactly aakhri 20 lines show karni chahiye.

  Ye lines ek easy-to-read format mein honi chahiye aur har line mein ye information show honi chahiye:
- Time
- Level
- Event
- Short chat ID
- Details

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
