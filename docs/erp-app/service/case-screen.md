# Service: the case screen

The agent's screen for one customer's report: a unit picker that offers only their units; the link to the chat; an Issue that closes itself when its work is done; and a title that
tells the truth. No ERPNext field is hidden or changed.

- **One call, for any screen.** The serial picker reads `hub_erp.service.customer_summary.get(customer)` (whitelisted, one request). The Customer
  form's summary reads the contact and units with the same functions (`contact_of`, `units_of`, see [Service: the Customer summary and search](customer-360.md#service-the-customer-summary-and-search)), so the coverage of a unit
  has one source. It returns:

  | Key | Is |
  | --- | --- |
  | `customer` | `name`, `customer_name`, `phone`, `email`, `address`, `territory`. From the Customer's own copies, else its primary Contact and Address |
  | `units` | Each Serial No of the customer (up to 500): `serial_no`, `item_code`, `item_name`, `installed_at`, `installation_date`, `components` (a row for each component the unit's coverage names: `component`, `covered` 0 or 1, `covered_until` ISO date or none, `lifetime` 0 or 1; "Whole unit" for a coverage with no component). The coverage is `coverage.resolve_many`, the rule every screen asks, for all units at once |
  | `issues` | The open Issues (up to 20), then the latest 5 finished ones. `open` says which. `name`, `subject`, `status`, `serial_no`, `opening_date`, `modified` |
  | `claims`, `rmas`, `visits` | The customer's open Warranty Claims, RMAs and visit Tasks (up to 20 each; a visit is a Task that serves a claim) |
  | `hidden` | The DocTypes the caller may not read. Each is read with the caller's own rights (`frappe.get_list`, `has_permission`), so a part they may not read is empty and named here, and a screen can say so rather than show a false zero. Support Team alone cannot read Customer or Serial No in ERPNext, so it sees less; a company gives the people at the case screen the rights (see [Rights by screen](rights-by-screen.md)), for example by Stock User |

- **Serial No picker.** The Issue's Serial No offers every serial that matches what is typed, with its model and customer under the number: a
  Serial No's customer is who bought it from the company (often a dealer), while the caller is often a business or an end customer, so the case's
  customer is not a filter. The **Pick a serial** button (**Change serial** once there is one) opens a search of every serial (by the start of its number) and the customer's
  registered serials with their coverage pills (`public/js/coverage_pill.js`); Register a serial shows for a serial that is not known yet, and each row found has its own Register when a customer can take that serial over (out of stock, with no owner or a dealer as owner) (see [Service: the pickers of the case](pickers.md#service-the-pickers-of-the-case)).
- **A case on a unit is its owner's.** An Issue that names a unit and no customer takes the unit's owner: the form fills it as soon as the
  unit is there (`issue.js`, also for "Issue +" on a Serial No), and the server on save (`claims.fill_customer_from_unit`, `before_validate`).
  A unit with no owner leaves the customer empty.
- **Conversation.** The Issue's custom field `conversation_url` (Data, URL) holds the link to the chat or call the case came from. The AI
  agent fills it when it opens the Issue. The form shows an **Open chat** button for it (a web address only; it opens in a new tab).
  The Issue's `validate` hook (`claims.check_conversation_url`) refuses a value that is not an http or https web address, such as
  `javascript:alert(1)`.
- **The Issue closes with its work.** When a claim becomes Closed or Cancelled or an RMA becomes Completed or Cancelled, and no other
  work of its Issue is still open (no claim that is not Closed or Cancelled, no RMA past Draft that is not Completed or Cancelled), the
  Issue becomes **Resolved**
  (`claims.resolve_issue_of`, `claims.resolve_issue_of_rma`), with an Info comment on the Issue that names the claim or the RMA. So a
  case solved by a refund or a replacement resolves too, and a repair sent in on an RMA resolves when the unit has gone back, not
  when its claim closes. ERPNext closes
  a Resolved Issue itself after the days in Support Settings. It runs when a visit closes the claim, when a person sets the claim to Closed or Cancelled in its
  form, and when an RMA is cancelled. A Draft RMA is not open work, so deleting one leaves nothing to resolve. ERPNext's own **Maintenance Visit** writes the claim with no hooks, so its submit (`claims.on_maintenance_visit_submit`) asks
  the same question for each claim it serves. An Issue that is already Resolved or Closed stays, and a Closed claim that is saved again without a new status does not resolve an Issue
  that someone reopened. The Issue is saved with the system's rights: the technician who completes a visit may not edit Issues.
- **A person's own claim or visit starts accepted.** A Warranty Claim a person makes starts Open, and a visit Task starts Scheduled, so there
  is no Approve step for one's own work (see [Review Workflows](../review-workflows.md#the-workflows)). An AI agent has no role that approves, so its drafts stay Proposed for a person.
- **The title is the real status.** The Workflows do not override the status, so a Warranty Claim reads Open, Work In Progress, Closed or Cancelled, and a
  Task keeps ERPNext's own words. A draft that still waits reads **Proposed** (state Proposed, status Open), in the list and on the form. A claim that a
  visit closed before anyone accepted it reads Closed, not Proposed.
- **A visit starts with a place.** **Book visit** on a claim gives the visit the claim's address and territory, else the customer's primary
  address and territory (see [Service: the visit](visit.md#service-the-visit)). A planned visit from a Maintenance Schedule keeps the schedule's own.

**Checking it.** `service/__tests__/test_customer_summary.py`, `test_claims.py` and `test_visits.py` check the logic with Frappe mocked. The Desk
scripts are checked with vitest (`public/js/__tests__/`, run through `node:vm`, so a test reads the file that ships; `npm test`). `service/__tests__/test_live_case_screen.py`
and `service/review/__tests__/test_live.py` check the call, the Issue that resolves, the visit address and the self-approving Workflow on a test site.
