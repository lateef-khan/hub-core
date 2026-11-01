# Service: intake and order

The second part of the service side. A customer's report is ERPNext's **Issue**; the order to put the unit right is
ERPNext's **Warranty Claim** (Odoo's repair order). Both now know the unit and what its coverage says (see [Service:
warranty coverage](warranty-coverage.md#service-warranty-coverage)). No ERPNext field is hidden or changed, and no Frappe Helpdesk: Issue is the ERP's ticket, and the
Desk (Chatwoot) stays where the conversation is.

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate, with the coverage fields above):

| Where | Field | Is |
| --- | --- | --- |
| Issue, after `issue_type` | `serial_no` (Link Serial No), `item_code` (Link Item, read-only: the unit's product), `conversation_url` (Data, URL) | The unit the customer reports on, and the link to the chat or call the case came from (see [Service: the case screen](case-screen.md#service-the-case-screen)) |
| Issue, after `resolution_details` | `resolution_type` (Link Resolution Type) | How a case solved with "Solved remotely" was solved (see [Service: the case path](case-path.md#service-the-case-path)) |
| Warranty Claim, after `customer` | `issue` (Link Issue), `sales_order` (Link Sales Order) | The report this claim serves, and the order that bills it (a saved Sales Order made from the claim fills it; see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)). Neither is needed: a claim can start without an Issue |
| Warranty Claim, after `amc_expiry_date` | `parts_covered`, `labor_covered` (Check) | What the unit's coverage says. A person may untick them; ticking one the coverage does not cover needs the override (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| Warranty Claim, after those, section "Coverage Override" (permlevel 1) | `coverage_override` (Check), `override_reason` (Small Text, needed when ticked), `override_by` (Link User, read-only), `override_on` (Datetime, read-only) | The approver's override of the coverage (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| Warranty Claim, after those | `parts` (Table of **Warranty Claim Part**, labelled "Items") | The items to add to the unit or take out of it. A company that calls them "parts" changes the label with a Translation (Customize Form, Change Label) |

**Warranty Claim Part** (a child table, module Hub ERP), Odoo's repair line:

| Field | Is |
| --- | --- |
| `action` | `Add` (a part for the customer) or `Remove` (the faulty part that comes out). The two do different things in [Parts and billing](parts-and-billing.md), so this one is a fixed list |
| `item_code`, `item_name`, `qty`, `serial_no` | The part. A quantity must be more than 0 |
| `warehouse` | Where an Added part is taken from, or a Removed part is put |
| `covered` | Given under warranty, so sold at rate 0 and charged to the Company's `warranty_expense_account`. Set per row; a row whose Item is set starts Covered as the unit's coverage covers that Item (its own component, else Parts). Only the coverage or the override lets it be ticked (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| `override_covered` ("Override Covered") | Read-only, set only by the server. The row was Covered when an approver saved the claim with the Coverage Override (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| `task` | The visit (a Task) that used or removed the part. It must be a Task of this claim (see [Service: the visit](visit.md#service-the-visit)) |
| `sales_order_item`, `stock_entry` | Read-only. Filled when the part is on a Sales Order, or received into stock (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |
| `delivery_doctype`, `delivery_name` ("Shipped On") | Read-only. The Delivery Note, or Sales Invoice that updates stock, that shipped the last of an `Add` part (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |
| `sent_out_doctype`, `sent_out_name` ("Sent Out On") | Read-only. The Stock Entry that scraps a `Remove` part, or the Purchase Receipt return that sends it back to the supplier (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)) |

**What happens**

- **Coverage on the forms.** An Issue or a Warranty Claim with a `serial_no` shows the coverage view at the top (see [Warranty
  components](warranty-coverage.md)), from `coverage.resolve`; the claim folds the list under "See parts". The claim asks for the day of its Issue Date;
  the Issue, for today. It is a whitelisted call, `hub_erp.service.claims.coverage_of(serial_no, on_date)` (`view`, and the sentence
  as `line`), open to a user who may read Issues or Warranty Claims (Support Team and Maintenance User have no right on Serial No in
  ERPNext).
- **Parts Covered and Labor Covered.** A claim that is **new**, or whose `serial_no` **changes**, takes the answer of the
  coverage on its Issue Date (`claims.fill_coverage`, a `before_validate` hook of Warranty Claim). The form shows the same answer as
  soon as the unit is typed, and keeps the two checks read-only until the claim is first saved and while its `serial_no` has an
  unsaved change. After that a person can untick them, and every later save keeps what the person set. To mark a covered unit as
  not covered, save the claim and then untick the check. Ticking a check the coverage does not cover needs the override (see
  [The warranty gate](warranty-gate.md)).
- **Warranty Claim button.** Create > **Warranty Claim** on a saved Issue that is not Closed (`claims.make_warranty_claim`, like
  ERPNext's "Task" button). It opens a claim with the Issue's customer, unit, company, text (`description`, else `subject`) and sender,
  and keeps the `issue` link. The claim is not saved until the person
  saves it. The Issue's **Connections** list the claims made from it.
- **SLA.** The first install of the service side turns on ERPNext's **Track Service Level Agreement** in Support Settings,
  together with the Warranty Starts On default (while nobody has saved that one). A site that already had the service side gets the
  switch once on its next migrate, from the patch `hub_erp.service.patches.turn_on_sla_tracking` (`patches.txt`). After that the
  switch stays as the user leaves it. A Service Level Agreement is data a company makes: ERPNext lets one apply to Issue and to Warranty Claim.
- **The AI agent** opens the claim as a draft: it starts in the review Workflow state **Proposed**, and a person
  moves it on (see [Agent access](../agent-access.md#agent-access)). A claim a person makes starts Open. Its parts rows go with it.
- A Warranty Claim is not submittable in ERPNext, and still is not. Its `status` is ERPNext's own.
