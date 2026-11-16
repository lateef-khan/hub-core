# Service: parts and billing

The fourth part of the service side: a claim's parts and time become ERPNext's own documents. No new DocType, and no ERPNext
field is hidden or changed. Every button opens or makes a **draft**: a person has the final say by submitting it (the AI agent may
press the buttons too; it cannot submit).

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Support Settings, section "Warranty and Service", after `rma_receipt_stock_entry_type` | `defective_parts_warehouse` (Link Warehouse) | Where "Receive removed parts" puts a faulty part, when its row names no warehouse |
| | `removed_parts_stock_entry_type` (Link Stock Entry Type) | What takes a removed part in. Empty: Material Receipt |
| | `labor_item` (Link Item, not a stock Item) | The service Item of the labor line on the invoice |
| Quotation, Sales Order, Sales Invoice, after `customer_name` | `warranty_claim` (Link Warranty Claim, read-only) | The claim the document bills. ERPNext's mapper copies it from a Quotation to its Sales Order and from a Sales Order to its Sales Invoice |
| Quotation Item, Sales Order Item, Delivery Note Item, Sales Invoice Item, after `item_name` | `warranty_claim_part` (hidden), `given_under_warranty` (Check, read-only) | The part row of the claim the line came from, and whether the line is free under the warranty. Both copy down the same chain |
| Warranty Claim, after `parts` | `billing_summary` (HTML) | The line the form fills under the parts |

The Company's `warranty_expense_account` (see [Service: warranty coverage](warranty-coverage.md#service-warranty-coverage)) is where the cost of free parts goes.

**The buttons** (a saved Warranty Claim that is not Cancelled; each shows only when it has work to do; **Make Sales Order** is a button of the top bar, since it is a next step of the case, and the others are under Create):

| Button | Makes |
| --- | --- |
| **Make Quotation** | A Quotation, not saved, with a line for each `Add` part that is on no live Quotation or Sales Order. ERPNext prices it (`set_missing_values`). A covered part is a free line: rate 0, 100% discount, `given_under_warranty`. Customer approval first: the Quotation's own Create > Sales Order carries its lines |
| **Make Sales Order** | The same lines on a Sales Order, not saved. A button of the top bar (see [Service: the case path](case-path.md#service-the-case-path)) |
| **Make Sales Invoice** | A Sales Invoice, not saved. It bills what the claim's submitted Sales Orders still have unbilled (ERPNext's own Sales Order to Sales Invoice, so a line billed after a Delivery Note is billed as ERPNext does), and adds the **billable, unbilled time of the submitted Timesheets on the claim's visits**: each row in the invoice's own `timesheets` table, and one line of the Labor Item (hours, and their average rate). ERPNext marks the Timesheets Billed when the invoice is submitted. A claim with no Sales Order and no time has nothing to bill; with time and no Labor Item, the button says to set it |
| **Receive removed parts** | One draft Stock Entry (type `removed_parts_stock_entry_type`, else Material Receipt) that takes each `Remove` part that is not in stock yet into the row's warehouse, else the Defective Parts Warehouse, at zero value (`allow_zero_valuation_rate`). Its name goes on each row's `stock_entry`. Cancelling or deleting the entry clears it, so the part can be received again. A Remove part must be a stock Item |
| **Scrap removed parts** | The next step for a removed part in stock (its `stock_entry` is submitted, and no live scrap or supplier return has it). One draft Material Issue Stock Entry that takes each such part out of the row's warehouse, else the Defective Parts Warehouse. Its name goes on each row's "Sent Out On" |
| **Return removed parts to supplier** | The other next step, for the same parts. It asks for the Supplier and, if you like, the supplier's own RMA number (`supplier_rma_no`). One draft Purchase Receipt return (`is_return`, against no receipt: the faulty part came out of a customer's unit, not off a purchase) of each part from that warehouse, at zero value, as it is in stock. Its name goes on each row's "Sent Out On". A credit from the supplier is a Debit Note a person makes on the supplier's invoice |

A part row is on **at most one live document**: a part that is on a draft or submitted Sales Order, or on a Quotation that is not Lost
or Expired, is left out of the next Quotation or Sales Order, and when every part is held the button says which documents hold
them. Add another part and the button takes only that one. Time is billed once: a Timesheet row that an invoice billed is not billed
again. A cover of **labor** is not a line: covered labor is not billable (`visits.default_billable`, by the Labor Item's component), so it is never invoiced.

**What a saved Sales Order tells the claim** (`billing.on_order_update`, a `doc_events` hook): the claim's `sales_order` (the newest live
order, unless the one it names is live) and each part row's `sales_order_item`. Cancelling or deleting the order puts them back.

**What a shipment tells the part row** (`billing.on_shipment_submit`, an `on_submit` hook of Delivery Note and Sales Invoice): a
submitted Delivery Note, or Sales Invoice that updates stock, whose line came from a part row writes itself on the row's "Shipped
On" once the row's Sales Order line is all delivered (ERPNext's own `delivered_qty`), so a part sent in two parcels counts as
shipped with the second. A return, and an invoice that moves no stock, ship nothing. Cancelling a shipment takes the mark off a row
whose line is no longer all delivered (`billing.on_shipment_gone`).

**What a scrap or a supplier return tells the part row** (`billing.on_sent_out_gone`, an `on_cancel` and `on_trash` hook of Stock
Entry and Purchase Receipt): cancelling or deleting the document that sent a removed part out clears the row's "Sent Out On", so the
two buttons offer the part again.

**A parts-only claim closes itself** (`billing.close_when_parts_done`, run by the same hook, and by any Sales Invoice of a claim's parts):
a claim that is Open or Work In Progress, has no open visit (a Task not Completed or Cancelled) and has at least one `Add` part,
becomes **Closed** when every `Add` part is shipped, or, for an Item that is not a stock Item and so never ships, is on a submitted
Sales Invoice that is not a return. It is saved as a person would close it in its form (with the system's rights), with
`resolved_by` the user who submitted the shipment and a `resolution_details` that names it, so its Issue resolves (see [Service:
the case screen](case-screen.md#service-the-case-screen)). A claim with an open visit waits: the visit closes it. `Remove` parts do not hold the claim open.
Cancelling the shipment opens such a claim again (`billing.reopen_when_parts_undone`, run by `billing.on_shipment_gone`): a
**Closed** claim with no Fully Completed visit whose `Add` parts are no longer all done becomes **Open**, with its resolution cleared,
saved the same way, and its Issue, when **Resolved**, is **Open** again with a note that names the cancelled document
(`claims.reopen_issue`). A claim that a Fully Completed visit closed stays Closed.

**Where the cost of a free line goes.** A Delivery Note or Sales Invoice line that is `given_under_warranty` with rate 0 gets the Company's
`warranty_expense_account` as its `expense_account` (`billing.set_warranty_expense_account`, a `validate` hook). The Delivery Note
then posts the parts' stock cost to that account, not to cost of goods sold. A Company with no such account keeps the default, and a
message says so. A free replacement line of an RMA is marked the same way (see [Service: RMA](rma.md#service-rma)). A line whose rate someone raised above 0 is not free: it keeps
the default account.

**The totals line** under the parts (`billing.billing_summary`, a whitelisted call the form makes) shows, in the company's currency:
*Warranty cost (covered parts)*: the quantity of each covered `Add` part times its stock cost (the valuation rate of the warehouse that has most of it, else the
Item's valuation rate or last purchase rate); *Customer pays*: the uncovered `Add` parts at the price the Sales Order would give, plus the
billable time of the claim's submitted Timesheets (parts and labor are shown apart). It counts all the claim's parts and time, billed or not.

**Taking payment before shipping.** A claim's order has free lines and paid lines, and its Grand Total counts only the paid
ones. An order the customer must pay first waits in the ship queue's **Awaiting payment** stage and cannot be picked or shipped
until it is paid (see [Ship queue](../ship-queue.md#ship-queue)): the **Ship items** button is hidden, and a Delivery Note or a
Sales Invoice with Update Stock for it is refused until it is paid. An order with no payment due (every line free, Grand Total 0) or
with a Payment Terms Template (a customer with credit terms ships first and pays the invoice) skips that stage. The order is
paid when its Advance Payment Status is Fully Paid, or its Advance Paid covers the amount due (the Rounded Total, else the Grand
Total), or its submitted Sales Invoices cover that amount and have nothing outstanding. Take the payment in one of these ways;
Hub Core adds no button for any of them:

*The pay link* (ERPNext's own Payment Request):

1. On the submitted Sales Order, **Create > Payment Request**. ERPNext opens the request for what is still due (the Rounded
   Total, else the Grand Total, less the advance paid), to the order's contact email, through the Company's default Payment
   Gateway Account. Check it: the draft is the preview.
2. **Submit** it. ERPNext emails the pay link.
3. The customer pays on the gateway's page, signed in or not (see [Paying on Frappe 16](../shop.md#paying-on-frappe-16-shoppaymentpy)). The request becomes
   Paid, ERPNext makes a Payment Entry against the order (an advance), and the order's **Advance Payment Status** becomes
   **Fully Paid**.

*A card taken by phone* (ERPNext's own Payment Entry): on the Sales Order, **Create > Payment**, for the amount taken. Submit it.
ERPNext adds it to the order's **Advance Paid** and leaves Advance Payment Status as it was, because that status counts Payment
Requests only. The ship queue reads Advance Paid too, so a Payment Entry that covers the amount due (the Rounded Total, else the
Grand Total) releases the order. A part payment does not: the order stays in Awaiting payment until what was paid covers it.

*A payment on the invoice*: if the order's Sales Invoice was made first (Make Sales Invoice, without Update Stock), take the
payment against the invoice instead (a Payment Entry or a Payment Request on it). The order is released once its invoices bill
the amount due and nothing is outstanding on them.

Any way, the order then moves on by itself, to Ready or Back ordered, as soon as the payment is submitted. Nobody moves it.
Cancelling the payment puts it back in Awaiting payment. Then ship it as usual (Print pick sheets in the ship queue). To send the
pay link email again, use **Resend Payment Email** on the request.

**Set up the gateway** (once, in ERPNext; Hub Core holds no gateway keys). Here PayPal is one example; another gateway has its own settings:

1. **Outgoing email**: an Email Account with "Enable Outgoing" and "Default Outgoing" on. The pay link goes out by email.
2. **PayPal Settings**: API Username, API Password and Signature ("Use Sandbox" to try it first). Saving it makes the
   Payment Gateway "PayPal".
3. **Payment Gateway Account**: Payment Gateway "PayPal", the Company, the Payment Account (the bank or cash account the money
   goes to, in the order's currency), Payment Channel "Email", and **Is Default** on. Its "Default Payment Request Message" is
   the email's text.
4. **Rights**: Create > Payment Request shows to a user who may create a Payment Request. Accounts User may; for the people
   who take the calls, give their role Read, Write, Create and Submit on Payment Request in the Role Permission Manager.

**Good to know.** A part with no price in the price list is a line at rate 0 for the person to fill in, as ERPNext does. The Warranty Claim form starts a part
row Covered as the unit's coverage covers its Item; the server does not guess, so a row made through the API is covered only when it says so, and the
warranty gate refuses one the coverage does not cover (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)).
