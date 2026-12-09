# Service: the case path

A case is a chain of records: the Issue, the Warranty Claim made from it, the Sales Order that bills the claim's items, the shipment
that sends them and the visits of the claim. Every record names the one before it (`issue`, `warranty_claim`), so a form can find the whole
chain. The forms stay the home of the work. This section is the bar that shows where a record stands in its case, and the button of the
step that is next on each form.

- **The Case path bar.** A strip of five steps, **Case, Claim, Order, Shipped, Visit**, on the Issue, Warranty Claim, Sales Order, Delivery Note and
  visit Task forms (a Sales Order and a Delivery Note only when they come from a claim, so an ordinary one is unchanged). In the dashboard
  of a form with no tabs, and at the top of the first tab of a tabbed form (`public/js/form_section.js`). A done step has a tick and a link to its record; the step that is next is dark and says what to do
  ("Ship items"); later steps are gray; the record on the screen says "(this)". A step the user may not read says "not shown to your role" and is never the next step. The Issue shows no bar until it has a claim.
- **One call, and one rule.** `hub_erp.service.case_path.case_path(doctype, name)` (whitelisted) finds the claim from any record of the chain and returns the
  `steps` (`key`, `state`, `doctype`, `name`, `action`, `this`), the `next` key, the claim's `issue`, and `claim_position` and `claim_count` (see below). Every record is read with the caller's rights. The rule is plain Python with no framework in it
  (`case_path_rule.py`):

  | Step | Is there | Is done when |
  | --- | --- | --- |
  | Case | The claim serves an Issue | Always: the bar is drawn from a claim |
  | Claim | Always | Always |
  | Order | The claim has an `Add` item or an order | A submitted Sales Order holds every item. Next, with the action "Make Sales Order", while an item is on no Quotation or order, "Submit the order" for a draft, and, while an item is on a Quotation only, "Submit the Quotation" for a draft Quotation and "Make Sales Order from the Quotation" for a submitted one (the step links the Quotation) |
  | Shipped | With Order | Every item has gone out (the rule of [Parts and billing](parts-and-billing.md) that closes a claim of parts only). Its action is "Ship items" |
  | Visit | Always | A visit exists and every visit is Completed. With no visit it is **optional**, and shows "if needed"; a visit that is booked and not finished is work still to do, with the action "Finish visit" (the step links the visit). "Book visit" is the action only while no visit exists |

  The first step that is not done and not optional is the next step, and the ones after it are to do. A Closed or Cancelled claim has no next step. An Issue's claim is its newest one that is not Cancelled.
- **Several claims under one Issue.** Each new try is a new Warranty Claim on the same Issue. The bar follows one claim: on the Issue, its newest claim that is not Cancelled; on any other form, the claim of that record, so an older claim's own form shows the bar of that claim. When the Issue has more than one claim that is not Cancelled, the Claim step reads **"Claim N of M"**. N is the place of the claim the bar follows, by creation; M is how many such claims the Issue has. When N is more than 1, the step also has a small **earlier tries** link that opens the Warranty Claim list filtered to that Issue; the oldest claim ("Claim 1 of M") has no link. The label is the same on every form that shows the bar. With one claim, or a claim that serves no Issue, the bar is as before and `claim_position` and `claim_count` are `null`. A Cancelled claim is not counted (and a Cancelled claim opened on its own form has no number); a claim the user may not read is not counted either, because the counts are read with the caller's own rights (`case_path_rule.claim_try` sets the numbers from the claims that `case_path._tries` found).
- **The next-step buttons**, in the top bar, not under Create, each only when it is a step the form can take:
  - **Issue** (open, saved): **Book visit** (`visits.make_task_of_issue` opens a visit of the case's open claim; with none, the claim is made when the visit is saved, so a visit closed without saving leaves nothing) and **Solved remotely**, while the case has no claim.
  - **Warranty Claim** (not Closed or Cancelled): **Book visit** (`visits.make_task`) and **Make Sales Order** (while an item is on no order). **Make Quotation**, **Make Sales Invoice** and the stock buttons stay under Create.
  - **Sales Order** of a claim (submitted, not Closed or On Hold, not Awaiting payment (see [Ship queue](../ship-queue.md#ship-queue)), with an item still to ship): **Ship items**, the Delivery Note that the ERP's own Create > Delivery Note opens. That menu item stays. An order in Ready or Picking, while Stock Reservation is on, ships through its pick sheet and has no Ship items (see [Ship queue](../ship-queue.md#ship-queue), "A note made by hand").
  - **Visit Task**: **Book visit** is the contractor picker (see [Service: contractors](contractors.md#service-contractors)).
- **Solved remotely** (`public/js/solve_remotely.js`, `service/solve_remotely.py`) is for a case that needs no item and no visit. A dialog asks the **Resolution Type** (optional) and what was done (required);
  `hub_erp.service.solve_remotely.solve(issue, resolution, resolution_type)` writes the text (as text, not markup) on the Issue's Resolution Details and the type on `resolution_type`, and sets the Issue **Closed**. It refuses an empty text, an Issue that is Resolved or Closed, a case with a claim or an RMA that is not over (that work closes the case, see [Service: the case screen](case-screen.md#service-the-case-screen)), and a type that is missing or disabled.
- **Resolution Type** is the company's list of ways to solve a case without sending anything (the DocType `Resolution Type`, module `Hub ERP`, like RMA Type). A new site starts with "Reset or setting",
  "Guidance given" and "Information given", made once (`resolution_types.py`); staff rename, disable or delete them, and a deleted one is not made again. System Manager manages the list and Support Team reads it. It sits in Quality > Resolution Type in the sidebar.

**Checking it.** `test_case_path_rule.py`, `test_case_path.py`, `test_solve_remotely.py`, `test_resolution_types.py` and the vitest files `case_path.test.js`, `solve_remotely.test.js`, `sales_order.test.js`, `delivery_note.test.js`,
`task.test.js` and `form_section.test.js` check the logic with the framework mocked. `test_live_case_path.py` and `test_live_solve_remotely.py` check the real chain, the rights and the Issue that closes on a test site.
