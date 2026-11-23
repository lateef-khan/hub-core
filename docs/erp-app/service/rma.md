# Service: RMA

The return side of the service side. ERPNext has returns (a Delivery Note or Sales Invoice return, a credit note, a Purchase
Receipt return) but no object that says *this customer may send these units back, and this is what happens to each*. The **RMA**
(return merchandise authorization) is that object. It is modelled on OCA's `rma`, ForgeFlow's `rma.order` and Dynamics 365's RMA,
and it adds no stock of its own: every move is an ERPNext document, made as a draft by a button. No ERPNext field is hidden or
changed.

**Three DocTypes** (module Hub ERP):

- **RMA Type** is the company's list of kinds of return, like ERPNext's Stock Entry Type: "Warranty exchange", "30-day refund", "Depot
  repair". The list is data; the one fixed thing is its `outcome` (Refund, Replace, Repair or Return), because the buttons act on it.
  `receive_unit` (on by default, for Refund and Replace) says whether the unit comes back: off, the customer is refunded or replaced
  without sending it in. `receipt_warehouse` is where a company-owned unit goes (empty: the Company's *Default Warehouse for Sales
  Return*). `disabled` stops a type being picked on a new line. **Refund**, **Replace**, **Repair** and **Return** (one per outcome) are made
  once, by site setup right after the wizard or by the first migrate that has them; rename, disable or delete them as you like and they are not made again. **Disable Repair** to turn repair send-ins off: RMA still
  works for the other outcomes.
- **RMA** (submittable, `RMA-.YYYY.-`) has the customer, company, request date, the `issue` that started it, the return-from
  contact and address, the lines, and a read-only `status`. **Submit authorizes the return**: the number goes to the customer. A
  company that wants a second approval adds a Workflow, which is user data. An AI agent can only open a draft.
- **RMA Item** is one unit (or one quantity of a product with no serial numbers): `serial_no`, `item_code`, `qty`, `rma_type`, the sale it came
  from (`against_doctype`, `against_name`, filled from the unit's stock history, and yours to change), and `coverage`, the sentence
  `coverage.resolve` gives for the unit on the request date. From "Progress" on the fields are read-only and filled by the buttons and the
  documents they make: `received_qty`, `received_on`, `receipt_doctype`/`receipt_name`, `credit_note`, `sales_order`, `replacement_serial_no`,
  `delivery_note`, `warranty_claim`, `returned_on`, `supplier_return`. They can change on a submitted RMA; so can `rma_type`, from Repair to Replace or Refund,
  while the claim is open and the unit has not gone back (OCA's `rma_repair` rule).

**Status** follows the lines: *Draft*, then *Authorized* on submit, *Partly Received* while some units are still to come in, *Received*,
*Completed* when every line is done, *Cancelled*. An RMA that becomes Completed or Cancelled resolves its Issue when nothing else of the Issue is
open (see [Service: the case screen](case-screen.md#service-the-case-screen)). A line is **done** when its last step is: Refund, the credit note is submitted; Replace,
the replacement was delivered; Repair, the unit went back **and** its claim is Closed; Return, the unit went back. An RMA cannot be cancelled once
a unit has moved or a document is still open: delete or cancel that first.

**The buttons** (under **Actions** on a submitted RMA; they work on the lines picked in the grid, or, with none picked, on every line they fit).
Each makes a **draft** and writes its name on the line, so a person submits it. None submits anything.

| Outcome | Button | Makes | Unit |
| --- | --- | --- | --- |
| Refund | Receive | a sales return of the sale, limited to the line's unit: a Delivery Note return with *Issue Credit Note* on (ERPNext makes the credit note when it is submitted), or, for a sale on a Sales Invoice that updated stock, a Sales Invoice return that updates stock | comes in, becomes the company's |
| Refund, type's `receive_unit` off | Make Credit Note | a Sales Invoice return that does not update stock, against the invoice that billed the sale | stays |
| Replace | Receive | one Stock Entry (type from the Support Settings entry *RMA Receipt Stock Entry Type*, default Material Receipt) that takes the unit into the type's receipt warehouse at **zero value** | comes in, becomes the company's |
| Replace | Make Replacement Order | one Sales Order for the new unit, at **rate 0 when the old unit is covered** on the order's date (by Support Settings' Component for Free Replacement, or by any component when that is blank) (`warranty_gate.replacement_covered`), else at the price list's rate. Each line keeps its RMA line (`rma_item`), so the order's warranty gate checks it on every save. Change the Item first if the replacement is another product | goes out |
| Repair | Mark Received, then Make Warranty Claim, then Mark Returned | a Warranty Claim (`rma`, serial, customer, Issue and the coverage answer filled). The other two buttons only record the date | **not put into stock** |
| Return | Mark Received, Mark Returned | nothing | **not put into stock** |
| Refund, Replace (unit in stock) | Return to Supplier | a Purchase Receipt return against the receipt that brought the unit in (the one on its Serial No, or the one you name) with the supplier's own number in `supplier_rma_no` | goes out |

*Why a repair is not put into stock.* The unit stays the customer's, and ERPNext has no owner on stock. Every way in and out damages the Serial
No: a Material Issue marks it Consumed, a zero-rate Delivery Note restarts its warranty. So the RMA line records `received_on` and `returned_on`, an optional
**Shipment** (it has a new `rma` link) tracks the parcel both ways, and the Serial No is never touched: its customer and warranty dates stay. A company that
wants the unit on its shelf receives it at zero value into its own warehouse by hand; the coverage re-stamp (`stock.py`) puts back the dates after each move.

*Mark Received* and *Mark Returned* record a fact with no draft behind them, so the AI agent is refused them: a person says a unit arrived or left.

**What the documents tell the line** (`service/rma/events.py`, `doc_events` of Delivery Note, Sales Invoice, Stock Entry, Purchase Receipt,
Sales Order and Warranty Claim):

- A return Delivery Note, a return Sales Invoice that updates stock, or a Stock Entry that was the line's receipt sets `received_qty` and `received_on` when it is submitted.
- A return Sales Invoice sets `credit_note`: the one a button made, or the one ERPNext made when the return Delivery Note was submitted. A credit note that takes
  no unit back also **voids the unit's coverage**, as a return that takes it back does (`sales.py`; the refund voids the coverage).
- A Delivery Note that delivers the order row made for a line (its `so_detail`) sets `returned_on`, `replacement_serial_no` and `delivery_note` and calls `coverage.move`: the new unit **keeps the old unit's end dates**, the
  old coverage is voided with "Replaced under RMA-…". This runs before the sale's own, so the new unit does not also get a second standard coverage; a replacement of a unit that had no
  coverage gets the Item's standard coverage as any delivery does.
- A replacement goes out on a Delivery Note. A Sales Invoice that updates stock is refused when a row delivers a replacement order row
  ("Deliver an RMA replacement on a Delivery Note"), since only the Delivery Note moves the coverage.
- A Warranty Claim saved by anyone works the status out again; a Repair line is done only when its claim is Closed.
- Cancelling or deleting any of these documents makes the line forget it, so its button can make the document again. Cancelling the Delivery Note of a
  replacement voids the coverage the new unit took over and does not give the old unit its coverage back: both units have none for a while. When the order
  row is delivered again, `coverage.move` gives the new unit the end dates of the coverage it voided under "Replaced under RMA-…" (that coverage stays
  voided), and neither the delivery nor an invoice that bills it gives the unit a standard coverage too.

**Make RMA.** *RMA* under **Create** on an Issue, a submitted Delivery Note or Sales Invoice (one line per unit), and a Serial No (`actions.make_rma`). It opens an unsaved
RMA with the customer, company, Issue and the sale of each unit (`lines.sale_of` reads the unit's last outward Delivery Note or Sales Invoice from its Serial and Batch Bundles). The
Issue's **Connections** list its RMAs.

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Warranty Claim, after `sales_order` | `rma` (Link RMA) | The return a repair claim was made for |
| Shipment, after `shipment_delivery_note` | `rma` (Link RMA) | The return a parcel belongs to |
| Purchase Receipt, after `supplier_delivery_note` | `supplier_rma_no` (Data, shown on a return) | The supplier's own number for a return to them |
| Support Settings, after `warranty_starts_on` | `rma_receipt_stock_entry_type` (Link Stock Entry Type) | What takes a replaced unit in. Empty: Material Receipt |
| Delivery Note and Sales Invoice, after `return_against` | `rma` (Link RMA, read-only) | The RMA a return was made for. The Receive and Make Credit Note buttons set it before the return is saved, so a company hook can read it. The credit note ERPNext makes from a return Delivery Note gets it after it is submitted. Not copied |
| Sales Order Item, after `item_name` | `rma_item` (Data, hidden) | The RMA line a replacement line replaces (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)). It is copied like `given_under_warranty`, so an amended order keeps it |

**Left for the other parts of the service side.** A free replacement line is marked `given_under_warranty` and its rate is 0; the Delivery Note and the Sales Invoice post its cost to the Company's
`warranty_expense_account` (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)). A company app adds its own RMA Types and Workflow states. Permissions: RMA and RMA Type may be read by Stock User, Sales User, Support Team and Maintenance User; RMA may
be created and changed by them (Stock User, Sales User, Support Team, Maintenance User), and submitted and cancelled by System Manager, Stock Manager, Sales Manager and Support Team.

**Checking it on a site.** `service/rma/__tests__/test_live.py` runs every outcome from request to done with ERPNext's own documents: start a test site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`), then `bench --site erp run-tests --module hub_erp.service.rma.__tests__.test_live`.
