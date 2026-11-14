# Workflow guards

Frappe's **Workflow** moves a record through states, and each transition says who may take it and when (its
Condition). Hub Core uses it as it is, for approvals on any DocType. It adds two boxes on the Workflow form and a setup
check, and nothing on the DocType the Workflow runs on. A Workflow nobody ticks works as Frappe made it.

## The two boxes

Frappe's Workflow docs (https://docs.frappe.io/erpnext/workflows) say that once a Workflow is active the document "will
function based on your Workflow". On the server that is not so. Frappe checks a Workflow when a record's state changes,
and the form hides Submit and greys out the fields, but the server does not check two things, so the REST API (and the
desk's own `savedocs`) can go around an approval:

- A plain **Submit** keeps the state, so Frappe's check passes, and then Frappe moves the record to the first submitted
  state. A Submit that names another draft state goes through the same way.
- **Only Allow Edit For** of a state is checked in the browser only.

| Box (on Workflow) | What it does |
| --- | --- |
| **Submit only through the Workflow** (`submit_only_through_workflow`) | Every Submit counts as one of the Workflow's transitions from the saved state: into the submitted state the record names (the Workflow's button, or an API call that sets the state itself), or else into any submitted state. It is the first that the user may take (role, Condition, self approval), with the Condition run on the record being submitted, not on the saved one that Frappe's own check reads. A plain Submit gets that transition's state and its Update Field, as the button gives. A record inserted already submitted is checked from the first state, and Frappe sets its state, because Frappe refuses a new record in any other state. None open: refused with "<name> is <state>: use the Workflow's actions". Code that submits with `ignore_permissions` (a web shop order, a job) is held to the Condition only, and Frappe sets the state as before. A plain Submit does not run the transition's Transition Tasks; the Workflow's button does. (`workflow_guards/submit_guard.py`, a `"*"` `before_submit` hook) |
| **Enforce Only Allow Edit For on the server** (`enforce_allow_edit`) | A user who holds none of the saved state's Only Allow Edit For roles may change only the state, the Update Field of the state they move it to, and the docstatus of a Submit: what the Workflow's buttons change. Any other field, or a row added, removed or changed, is refused; a value that only moves between empty and None (as `fetch_from` does on save) is not a change. Frappe still checks that the move is one of their transitions. A new record and code with `ignore_permissions` are not checked. (`workflow_guards/edit_guard.py`, a `"*"` `before_validate` hook) |

When **Submit only through the Workflow** is ticked, saving the Workflow is refused while a role on a transition into a
submitted state has no Submit right on the DocType, and the message names the roles (`workflow_guards/guarded_workflow.py`,
an `extend_doctype_class` of Workflow). Such a role could press the button and only get Frappe's "not permitted".

The AI agent keeps its own stricter rule on every Workflow, ticked or not ([AI agent access](agent-access.md)).

## Conditions

A Workflow transition's **Condition** (and an Update Value marked "evaluate as expression") gets the record as `doc`, a
dict: read a field as `doc.customer` or `doc.get("customer")`, and the lines as `doc.get("items")` or `doc["items"]`.
`doc.items` is the dict's own `items` method, not the lines. Frappe's safe evaluator has no `any`, `len` or `sum`; a list
comprehension works, and an empty list counts as no:

    [row for row in doc.get("items") if row.given_under_warranty]

To read other records, use the names Frappe gives every Workflow condition (`frappe.db.get_value`, `frappe.db.get_list`,
`frappe.session` and `frappe.utils.now_datetime`, `add_to_date`, `get_datetime`, `now`). Hub Core adds no names to
Workflow conditions. These forms work in Frappe 16:

| To ask | Write |
| --- | --- |
| A field of another record | `frappe.db.get_value("Customer", doc.customer, "customer_group")` |
| Whether a record matches | `frappe.db.get_value("Customer", {"name": doc.customer, "disabled": 0}, "name")` (None when none does) |
| How many records match | `frappe.db.get_value("Sales Order", {"customer": doc.customer, "docstatus": 1}, [{"COUNT": "name"}])` |
| Whether a tree record is under another | `frappe.db.get_value("Customer", {"name": doc.customer, "customer_group": ["descendants of (inclusive)", "Commercial"]}, "name")` |
| A date some days ago | `frappe.utils.add_to_date(frappe.utils.now_datetime(), days=-90)`, for a filter such as `{"creation": [">=", ...]}` |

These do not work: an SQL function as a string (`"count(name)"`: Frappe asks for the dict form `{"COUNT": "name"}`),
`len(...)`, and `frappe.utils.date_diff` (not one of the names). `frappe.db.get_value` reads as the system;
`frappe.db.get_list` applies the user's permissions, so it can give two users two answers for one record.

## Free warranty parts need approval after submit

With **Submit only through the Workflow** ticked on the Sales Order Workflow, ERPNext's **Update Items** on a submitted
order may not raise the stock quantity (Qty times Conversion Factor, so a bigger UOM counts too) of a line Given Under
Warranty, unless the user holds Support Settings' Warranty Approver Role (empty: the `warranty_approver` row of the [role choices](access.md#role-choices), default Maintenance Manager). A free line
cannot be added after submit at all. A submitted order cannot go back to its approval state, so this is the approval
again ([Service: the warranty gate](service/warranty-gate.md)).

## Example: approve every order with a free warranty part

The setup a company makes, in **Workflow** (no code). Hub Core makes no Workflow record.

- **Workflow Name**: Sales Order Approval. **Document Type**: Sales Order. **Is Active**: on. **Don't Override Status**:
  on (ERPNext keeps the order's own status). **Send Email Alert**: on, so the approver gets the Workflow Action email.
- **Submit only through the Workflow**: on. **Enforce Only Allow Edit For on the server**: on.
- Leave **Is Optional State** off on every state. An optional state is one a record may skip, which is not what an
  approval is.

States:

| State | Doc Status | Only Allow Edit For |
| --- | --- | --- |
| Draft | 0 | Sales User |
| Draft | 0 | Hub Agent (only if the AI agent drafts orders: its own rule needs an editor row) |
| Pending Approval | 0 | Maintenance Manager |
| Approved | 0 | Maintenance Manager |
| Submitted | 1 | Sales User |
| Cancelled | 2 | Sales User |

Transitions (the Condition is `FREE` = `[row for row in doc.get("items") if row.given_under_warranty]`):

| State | Action | Next State | Allowed | Allow Self Approval | Condition |
| --- | --- | --- | --- | --- | --- |
| Draft | Submit | Submitted | Sales User | on | `not FREE` |
| Draft | Ask approval | Pending Approval | Sales User | on | `FREE` |
| Pending Approval | Approve | Approved | Maintenance Manager | off | |
| Pending Approval | Refuse | Draft | Maintenance Manager | off | |
| Approved | Submit | Submitted | Sales User | on | |
| Submitted | Cancel | Cancelled | Sales User | on | |

Type the full expression in each Condition (Frappe has no names for a condition). The approver role is the Warranty
Approver Role of Support Settings; a company with another role puts it in the rows above. The approver needs Read and
Write on Sales Order (for example the Sales User role too). A line is Given Under Warranty only from a covered claim
line or an RMA replacement ([Service: the warranty gate](service/warranty-gate.md)), so `FREE` is every order that gives
a part free.

An order with no free line shows **Submit** as before. An order with a free line shows **Ask approval**; then the
approver sees **Approve** and **Refuse**, and cannot approve an order they made. After **Approve** the sales user
submits it.

A rule that reads other records, as an example only: an order from a Warranty Claim also needs approval when the same
unit had another claim in the last 90 days. Add `or REPEAT` to Ask approval's Condition and `and not REPEAT` to Draft's
Submit, where `REPEAT` is:

    frappe.db.get_value("Warranty Claim", {
        "serial_no": frappe.db.get_value("Warranty Claim", doc.warranty_claim, "serial_no"),
        "name": ["!=", doc.warranty_claim],
        "creation": [">=", frappe.utils.add_to_date(frappe.utils.now_datetime(), days=-90)],
    }, [{"COUNT": "name"}]) > 0

Keep each pair of Conditions the opposite of each other, so an order always has one way on.
