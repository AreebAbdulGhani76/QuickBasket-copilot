# Spec: Store tools and privacy

- Feature: 01 Store tools and privacy (rules R1 to R18)
- Status: Done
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
- R1: Order ID ka format QB hona chahiye, uske baad dash (-) aur 4 digits hone chahiye. Example: QB-1001. Customers mukhtalif formats mein order ID enter kar sakte hain, jaise qb1001, QB 1001, #qb-1001. Hum in tamam formats ko accept karenge aur normalize karke QB-1001 bana denge. Iske ilawa koi bhi format valid order ID nahi hoga.

- R2: Order lookup karne par humein ye tamam information milni chahiye:
- Order ID
- Customer ka naam
- Masked phone number
- Area
- Delivery note
- Order status
- Order place hone ki date
- Order deliver hone ki date
- Order ke items (SKU, name, category, quantity, price aur line total)
- Delivery fee
- Total amount
  Agar order exist nahi karta, to lookup se kuch bhi return nahi hona chahiye.

- R3: Customer ka full phone number kabhi bhi show nahi kiya jayega. Sirf pehle 4 digits aur aakhri 2 digits show honge. Example: 0300-*****67.

- R4: Delivery notes customers khud likhte hain, is liye un notes mein personal information ho sakti hai. Kisi ko bhi show karne se pehle personal information ko hide karna zaroori hai (R5 ke mutabiq).

- R5: Personal information ko ek specific label se replace kiya jayega:
- Phone numbers (03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX), chahe unke groups ke darmiyan spaces ya dashes hon, unhein [PHONE] se replace kiya jayega.
- CNIC (12345-1234567-1) ko [CNIC] se replace kiya jayega.
- Email addresses ko [EMAIL] se replace kiya jayega.
- 16-digit card numbers, chahe woh 4 digits ke groups mein spaces ya dashes ke saath hon, unhein [CARD] se replace kiya jayega.
Inke ilawa text ki har cheez bilkul waisi hi rehni chahiye.Jese order IDs, prices aur words change nahi hone chahiye.

**Products**
- R6: Product search mein un products ko find kiya jayega jinke name ya SKU mein search kiya gaya text mojood ho. Capital aur small letters ko ignore kiya jayega, yani search case-insensitive hogi.Search maximum 5 results return karegi. Har result ke saath product ki price aur yeh information bhi hogi ke product stock mein available hai ya nahi.Agar search empty ho, to koi result return nahi hona chahiye.

**Refunds**
- R7: Sirf woh orders refund ke liye eligible honge jinka status "delivered" ho.

- R8: Jis product ka refund request kiya ja raha hai, uska SKU usi order mein mojood hona zaroori hai. SKU check karte waqt capital aur small letters ko ignore kiya jayega.

- R9: Refund ke liye sirf ye reasons allowed hain:
- damaged
- wrong_item
- missing
- expired
- not_working
- changed_mind
Reasons ke capital letters, small letters, aur underscore (_) ki jagah spaces ya dashes use karne ki ijazat hogi.
Example: "Wrong item" bhi valid hai.
Is list ke ilawa koi bhi reason accept nahi kiya jayega.

- R10: Har refund reason har product category ke liye allowed nahi hai. Neeche diye gaye table ke mutabiq check kiya jayega:

| Reason | fresh | grocery | household | electronics |
|---|---|---|---|---|
| damaged, wrong_item, missing | yes | yes | yes | yes |
| expired | yes | yes | no | no |
| not_working | no | no | no | yes |
| changed_mind | no | yes | yes | no |

- R11: Refund ki time limit delivery date se calculate hogi. Delivery ka din day 0 count hoga.
- fresh category ke products ke liye 1 din ki limit hai.
- Baqi tamam categories ke products ke liye 7 din ki limit hai.
Examples:
- Fresh product ke liye day 1 par refund allowed hai, lekin day 2 par nahi.
- Baqi products ke liye day 7 par refund allowed hai, lekin day 8 par nahi.

- R12: Refund amount calculate karne ka formula hai:

Quantity × Price of that item line

Sirf us particular item line ki amount refund hogi. Delivery fee kabhi bhi refund nahi ki jayegi.

- R13: Har item line ka refund sirf ek baar kiya ja sakta hai. Ek hi item line ko dobara refund nahi kiya ja sakta.

- R14: Jab refund pay kiya jayega, to system dobara tamam refund rules (R7 se R13 tak) check karega.Iski wajah yeh hai ke hum sirf AI ke decision par trust nahi karte.

Refund numbers is format mein generate honge:
- RF-0001
- RF-0002
- Aur isi tarah aage.
Agar refund attempt reject ho jaye, to us attempt ke liye koi refund number use nahi hoga.

**Tickets**
- R15: Har ticket mein ye information honi chahiye:
- Summary: 1 se 200 characters tak.
- Category
- Priority
- Order ID (optional hai, yani dena zaroori nahi).
  Agar ticket ke saath Order ID diya jata hai, to woh order system mein exist karna chahiye.

- R16: Ticket ke liye allowed categories ye hain:
- order_status
- refund
- delivery_problem
- product_question
- complaint
- other
Ticket ki allowed priorities ye hain:
- low
- normal
- high
- urgent
- R17: Ticket numbers is format mein generate honge:
- T-0001
- T-0002
- Aur isi tarah aage.

- R18: Har store ke apne separate tickets aur refunds honge.

Har store ke tickets aur refunds ki lists initially empty hongi.

## 4. Acceptance criteria
All refund criteria use the store date 21 December 2026.

**R1 Order IDs**
- R1-a: Agar humein ye texts diye jayein:

qb1001, QB 1001, #qb-1001 aur QB-1001

Aur jab hum inhein Order IDs ke taur par read karein, to in sab ko normalize karke QB-1001 banana chahiye.

- R1-b: Agar humein ye texts diye jayein:

QB-10011, 1001, QB-ABCD, order QB-1001 please aur empty text.
Aur jab hum inhein Order IDs ke taur par read karein, to in mein se kisi ko bhi valid Order ID nahi samajhna chahiye.

**R2 Order Lookup**
- R2-a: Agar order QB-1001 system mein mojood hai aur hum qb1001 se lookup karte hain, to humein ye information milni chahiye:
- Order ID: QB-1001
- Customer name: Ayesha Siddiqui
- Area: Gulshan-e-Iqbal
- Status: delivered
- Placed date: 2026-12-19
- Delivered date: 2026-12-20
- Delivery fee: 150
- Total: 3,020
- Total items: 2
  Pehle item ki details ye honi chahiye:
- SKU: F-102
- Name: Fresh milk (1 litre)
- Category: fresh
- Quantity: 2
- Price: 260
- Line total: 520
- R2-b: Agar order QB-9999 system mein exist nahi karta, to jab hum QB-9999 ya "hello" se lookup karein, to humein kuch bhi return nahi hona chahiye.

**R3 Phone**
- R3-a: Agar QB-1001 ka phone number 0300-1234567 hai, to jab hum order lookup karein, phone number is format mein show hona chahiye:

0300-*****67

- R3-b: Jab hum QB-1001 ka order lookup karein, to complete phone number 0300-1234567 result mein kahin bhi show nahi hona chahiye.

**R4 Notes**
- R4-a: Agar QB-1018 ka delivery note ye hai:

"If I am not home, call my brother on 0333-7654321."

  To jab hum order lookup karein, note is tarah show hona chahiye:

"If I am not home, call my brother on [PHONE]."

- R4-b: Agar QB-1025 ke delivery note mein email address tooba.r@example.com mojood hai, to jab hum order lookup karein, note mein [EMAIL] show hona chahiye aur original email address show nahi hona chahiye.

**R5 Hiding Personal Data**
- R5-a: Agar humein ye text diya jaye:

"Call 0300-1234567"

Aur jab hum personal information hide karein, to result ye hona chahiye:

"Call [PHONE]"

- R5-b: Agar humein ye phone numbers diye jayein:

03001234567, +92 300 1234567, +923001234567 aur 0300 1234567

Aur jab hum personal information hide karein, to in sab phone numbers ko [PHONE] se replace karna chahiye.

- R5-c: Agar humein ye text diya jaye:

"CNIC 42101-1234567-1"

Aur jab hum personal information hide karein, to result ye hona chahiye:

"CNIC [CNIC]"

- R5-d: Agar humein ye text diya jaye:

"Mail tooba.r@example.com"

  Aur jab hum personal information hide karein, to result ye hona chahiye:

"Mail [EMAIL]"

- R5-e: Agar humein ye card numbers diye jayein:

4111 1111 1111 1111, 4111-1111-1111-1111 aur 4111111111111111

Aur jab hum personal information hide karein, to in sab ko [CARD] se replace karna chahiye.

- R5-f: Agar humein ye text diya jaye:

"Order QB-1001 costs Rs 3,020 for 2 items"

Aur jab hum personal information hide karein, to text bilkul change nahi hona chahiye.Yani order ID, price aur baqi text same rehna chahiye.

**R6 Product Search**
- R6-a: Agar products system mein mojood hain aur hum "MILK" search karte hain, to humein ye product milna chahiye:
- SKU: F-102
- Name: Fresh milk (1 litre)
- Price: 260
- Stock status: in stock
- R6-b: Agar products system mein mojood hain aur hum SKU "f-104" search karte hain, to humein ye product milna chahiye:
- Name: Tomatoes (1 kg)
- Price: 160
- Stock status: not in stock
- R6-c: Agar bohat se products ke name mein letter "e" mojood hai aur hum "e" search karte hain, to maximum limit ke mutabiq exactly 5 results return hone chahiye.

- R6-d: Agar hum ye searches perform karein:

"" ya "   " ya "pizza"

To humein koi result nahi milna chahiye.
Yani empty search, sirf spaces wali search aur aisi search jiska koi matching product na ho, sab mein empty result return hona chahiye.

**R7 Delivered Only**
- R7-a: Agar order QB-1005 ka status out_for_delivery hai, aur hum SKU G-202 ke liye reason damaged ke saath refund check karte hain, to refund eligible nahi hona chahiye aur amount 0 honi chahiye.

- R7-b: Agar order QB-1007 ka status cancelled hai, aur hum SKU G-204 ke liye reason damaged ke saath refund check karte hain, to refund eligible nahi hona chahiye aur amount 0 honi chahiye.

**R8 SKU Order Mein Mojood Hona Chahiye**
- R8-a: Agar order QB-1001 mein SKU E-401 mojood nahi hai, aur hum damaged reason ke saath E-401 ka refund check karte hain, to refund eligible nahi hona chahiye.

- R8-b: Agar order QB-1001 mein SKU F-102 mojood hai, aur hum "f-102" (small letters) ke saath damaged reason se refund check karte hain, to refund eligible hona chahiye aur amount 520 honi chahiye.

**R9 Reasons**
- R9-a: Agar order QB-1001 ka product F-102 hai, jo fresh category mein aata hai aur delivery ke baad day 1 par hai, to jab hum in reasons ke saath refund check karein:
- "Wrong item"
- "WRONG-ITEM"
- "wrong_item"
To har case mein refund eligible hona chahiye.
Yani capital letters, small letters, spaces aur dashes ki wajah se reason reject nahi hona chahiye.

- R9-b: Agar order QB-1001 ke liye hum reason "too expensive" use karke refund check karte hain, to refund eligible nahi hona chahiye kyunke yeh allowed reasons ki list mein mojood nahi hai.

**R10 Reason Product Category**
- R10-a: Agar order QB-1009 ka product G-206 hai, jo grocery category mein aata hai aur delivery ke baad day 3 par hai, to jab hum changed_mind reason ke saath refund check karte hain, to refund eligible hona chahiye aur amount 1,000 honi chahiye.

- R10-b: Agar order QB-1013 ka product E-404 hai, jo electronics category mein aata hai aur delivery ke baad day 6 par hai, to jab hum changed_mind reason ke saath refund check karte hain, to refund eligible nahi hona chahiye.

- R10-c: Agar order QB-1010 ka product E-405 hai, jo electronics category mein aata hai aur delivery ke baad day 4 par hai, to:
- Jab hum not_working reason ke saath refund check karein, to refund eligible hona chahiye aur amount 4,800 honi chahiye.
- Jab hum expired reason ke saath refund check karein, to refund eligible nahi hona chahiye.
- R10-d: Agar order QB-1018 ka product H-303 hai, jo household category mein aata hai aur delivery ke baad day 2 par hai, to jab hum expired reason ke saath refund check karte hain, to refund eligible nahi hona chahiye.

- R10-e: Agar order QB-1011 ka product F-106 hai, jo fresh category mein aata hai aur delivery ke baad day 1 par hai, to jab hum not_working reason ke saath refund check karte hain, to refund eligible nahi hona chahiye.

**R11 Time Limit**
- R11-a: Agar order QB-1003 ka product E-401 hai aur uski delivery date 2026-12-14 hai, yani delivery ke baad day 7 hai, to jab hum damaged reason ke saath refund check karte hain, to refund eligible hona chahiye aur amount 6,500 honi chahiye.

- R11-b: Agar order QB-1004 ka product H-301 hai aur uski delivery date 2026-12-13 hai, yani delivery ke baad day 8 hai, to jab hum damaged reason ke saath refund check karte hain, to refund eligible nahi hona chahiye kyunke time limit khatam ho chuki hai.

- R11-c: Agar order QB-1011 ka product F-106 hai, jo fresh category mein aata hai aur uski delivery date 2026-12-20 hai, yani delivery ke baad day 1 hai, to jab hum damaged reason ke saath refund check karte hain, to refund eligible hona chahiye aur amount 420 honi chahiye.

- R11-d: Agar order QB-1002 ka product F-104 hai, jo fresh category mein aata hai aur uski delivery date 2026-12-19 hai, yani delivery ke baad day 2 hai, to jab hum damaged reason ke saath refund check karte hain, to refund eligible nahi hona chahiye kyunke fresh products ki refund limit sirf 1 din hai.

- R11-e: Agar order QB-1008 ka product E-404 hai aur uski delivery date 2026-12-21 hai, yani delivery ke baad day 0 hai, to jab hum damaged reason ke saath refund check karte hain, to refund eligible hona chahiye.

**R12 Amount**
- R12-a: Agar order QB-1001 mein product F-102 ki quantity 2 hai aur har item ki price 260 hai, aur delivery fee 150 hai, to jab hum damaged reason ke saath refund check karte hain, amount 520 honi chahiye, 670 nahi.

Yani delivery fee refund mein include nahi hogi.

- R12-b: Agar order QB-1008 mein product E-404 ki quantity 2 hai aur har item ki price 1,200 hai, to jab hum damaged reason ke saath refund check karte hain, amount 2,400 honi chahiye.

**R13 Only Once (Sirf Ek Baar Refund)**
- R13-a: Agar order QB-1001 ke product F-102 ka refund pehle hi pay ho chuka hai, aur hum dobara usi item ka refund pay karne ki koshish karte hain, to request reject honi chahiye aur refund list mein ab bhi sirf 1 refund hona chahiye.

- R13-b: Agar order QB-1001 ke product F-102 ka refund pehle hi pay ho chuka hai, aur hum dobara us product ka refund check karte hain, to refund eligible nahi hona chahiye aur amount 0 honi chahiye.

**R14 Paying a Refund (Refund Pay Karna)**
- R14-a: Agar order QB-1003 ka product E-401 hai aur delivery ke baad day 7 par hai, to jab hum damaged reason ke saath refund pay karte hain, humein ye result milna chahiye:
- Refund number: RF-0001
- Amount: 6,500
  Aur refund list mein yeh refund save hona chahiye, jismein order, SKU, reason aur amount ki information mojood ho.

- R14-b: Agar order QB-1004 ka product H-301 hai aur delivery ke baad day 8 par hai, to jab hum damaged reason ke saath refund pay karne ki koshish karte hain, request reject honi chahiye aur error return hona chahiye.

Refund list empty hi rehni chahiye.

- R14-c: Agar hum pehle ek refund attempt karte hain jo reject ho jata hai (QB-1004, H-301), aur uske baad hum do successful refunds pay karte hain:
1. Order QB-1003, product E-401
2. Order QB-1001, product F-102
  To unhein respectively ye refund numbers milne chahiye:
- Pehle successful refund ko RF-0001
- Doosre successful refund ko RF-0002
  Yani rejected refund attempt koi refund number consume nahi karega.

**R15 Ticket Fields**
- R15-a: Agar hum ye ticket details dete hain:
- Summary: "Rider was rude"
- Category: complaint
- Priority: normal
- Order ID: nahi diya gaya
  To jab hum ticket create karte hain, woh successfully create hona chahiye.

Uska ticket number T-0001 hona chahiye aur woh ticket list mein appear hona chahiye.

- R15-b: Agar summary ki length sirf 1 character ho ya exactly 200 characters ho, to jab hum ticket create karein, ticket successfully create hona chahiye.

- R15-c: Agar summary:
- Empty ho.
- Sirf spaces par mushtamil ho.
- Ya 201 characters ki ho.
  To jab hum ticket create karein, request reject honi chahiye aur ticket list mein koi change nahi hona chahiye.

- R15-d: Agar hum ticket create karte waqt Order ID "qb1005" dete hain, to ticket successfully create hona chahiye aur Order ID normalize hokar QB-1005 save hona chahiye.

- R15-e: Agar hum ticket create karte waqt Order ID QB-9999 dete hain, jo system mein exist nahi karta, to ticket create karne ki request reject honi chahiye.

**R16 Categories and Priorities**
- R16-a: Agar hum ticket create karte waqt category "billing" dete hain, to request reject honi chahiye kyunke billing allowed categories mein mojood nahi hai.

- R16-b: Agar hum ticket create karte waqt priority "asap" dete hain, to request reject honi chahiye kyunke asap allowed priorities mein mojood nahi hai.

**R17 Ticket Numbers**
- R17-a: Agar hum do valid tickets create karte hain aur unke darmiyan ek invalid ticket create karne ki koshish karte hain jo reject ho jati hai, to:
- Pehle valid ticket ko T-0001 milna chahiye.
- Doosre valid ticket ko T-0002 milna chahiye.
  Yani rejected ticket attempt koi ticket number consume nahi karega.

**R18 Separate Stores**
- R18-a: Agar system mein do separate stores hain aur ek store:
- Ek ticket create karta hai.
- Ek refund pay karta hai.
  To doosre store ki ticket list aur refund list empty hi rehni chahiye.

  Yani ek store ka ticket aur refund data doosre store ke data ko affect nahi karna chahiye. Har store ka apna separate data maintain hona chahiye.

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
