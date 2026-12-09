# Service: the case path bar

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
  | Shipped | With Order | Every item has gone out (the rule of [Parts and billing](../parts-and-billing.md) that closes a claim of parts only). Its action is "Ship items" |
  | Visit | Always | A visit exists and every visit is Completed. With no visit it is **optional**, and shows "if needed"; a visit that is booked and not finished is work still to do, with the action "Finish visit" (the step links the visit). "Book visit" is the action only while no visit exists |

  The first step that is not done and not optional is the next step, and the ones after it are to do. A Closed or Cancelled claim has no next step. An Issue's claim is its newest one that is not Cancelled.
- **Several claims under one Issue.** Each new try is a new Warranty Claim on the same Issue. The bar follows one claim: on the Issue, its newest claim that is not Cancelled; on any other form, the claim of that record, so an older claim's own form shows the bar of that claim. When the Issue has more than one claim that is not Cancelled, the Claim step reads **"Claim N of M"**. N is the place of the claim the bar follows, by creation; M is how many such claims the Issue has. When N is more than 1, the step also has a small **earlier tries** link that opens the Warranty Claim list filtered to that Issue; the oldest claim ("Claim 1 of M") has no link. The label is the same on every form that shows the bar. With one claim, or a claim that serves no Issue, the bar is as before and `claim_position` and `claim_count` are `null`. A Cancelled claim is not counted (and a Cancelled claim opened on its own form has no number); a claim the user may not read is not counted either, because the counts are read with the caller's own rights (`case_path_rule.claim_try` sets the numbers from the claims that `case_path._tries` found).
