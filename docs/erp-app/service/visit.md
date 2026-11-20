# Service: the visit

The third part of the service side. A technician's trip to a unit is ERPNext's **Task**, not a Maintenance Visit: a Task has
a calendar, an Assign To, a Timesheet and a status, so a repair and a planned service use one calendar and one time path.
ERPNext's own "Maintenance Visit" buttons stay. No ERPNext field is hidden or changed.

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Support Settings, section "Warranty and Service" | `field_service_project` (Link Project) | The Project a new visit goes under. Empty (the default): the visit has no Project |
| Task, section "Service Visit", in the Details tab after `is_milestone` (ERPNext puts a tab break right after `description`, so a field placed there fell in Dependencies) | `warranty_claim` (Link Warranty Claim) | The order this visit serves |
| | `make_claim` (Check, hidden) | Set on a visit opened by **Book visit** on an Issue with no claim: its first save makes the claim (`visits.claim_on_insert`) and clears it |
| | `maintenance_schedule_detail` (Link, read-only) | The planned visit of a Maintenance Schedule this Task serves |
| | `customer`, `service_address`, `territory` | Where the visit is. Fetched from the claim when empty, so a person can change them. `territory` is for an Assignment Rule that sends the visit to a technician |
| | `serial_no`, `item_code` | The unit (fetched from the claim when empty) and its product (read-only) |
| Task, section "Visit Result" | `completion_status` (Partially Completed or Fully Completed), `work_done`, `signed_by`, `customer_signature` | How the visit ended. `completion_status` is needed when a visit of a claim or of a schedule row is Completed |

The visit's window is the Task's own `exp_start_date` and `exp_end_date`; its time is the Timesheets on the Task.

**Make a visit**

- **Warranty Claim**: the button **Book visit** on a saved claim that is not Closed or Cancelled (`visits.make_task`; the server refuses a Cancelled claim). It opens a Task with
  the claim's customer, address, unit, territory, Issue and complaint, under `field_service_project`. A claim that has no address or territory (the one made from an Issue has neither) gives the visit the customer's primary address and territory (`visits.customer_place`); a claim's own value wins. ERPNext's own **Maintenance Visit** button stays under Create, and the Issue's Create > Task is ERPNext's own. The Issue has a **Book visit** too: it opens the visit of the Issue's open claim. When the Issue has none, the visit is made from the Issue and its claim is made only when the visit is saved, in the same save, since a visit serves a claim; a visit closed without saving leaves nothing (`visits.make_task_of_issue`, `visits.claim_on_insert`; see [Service: the case path](case-path.md#service-the-case-path)). A claim can have many visits.
  The claim's **Connections** list them. A part row's `task` can name only a visit of this claim.
- **Maintenance Schedule**: Create > **Task** on a submitted schedule that still has a Pending row asks which row, then opens a
  planned visit for it (`visits.make_task_from_schedule`), dated on the row's scheduled date. A row has one open Task at a time,
  and a row that is done makes none. A row for more than one unit makes a Task with no unit.
- Neither Task is saved until a person saves it. An AI agent can make one the same way; it starts in the Task's review Workflow
  state **Proposed** (see [Review Workflows](../review-workflows.md#the-workflows)).

**What a saved Task does** (`visits.on_task_update`, a `doc_events` hook; it moves the claim and the row only when status, completion
status or one of the two links changed):

| Task | Warranty Claim |
| --- | --- |
| Working | Work In Progress |
| Completed, Partially Completed | Work In Progress |
| Pending Review (a contractor's finished job, see [Result review](contractors.md)) | No change, except that Undo approval reopens (Work In Progress) a claim that this visit's approval closed |
| Completed, Fully Completed | Closed, with `resolution_date` (now), `resolved_by` (the Task's Completed By, else the user who saved) and `resolution_details` (the Task's Work Done). The claim's Issue then becomes Resolved when this was its last open claim (see [Service: the case screen](case-screen.md#service-the-case-screen)). |
| Any other status, Cancelled included | No change |

When a claim has several visits, it follows the Completed visit that finished last (the latest Completed On, then the latest
made), not the one saved last. A Completed visit, Partially or Fully, that finished before another Completed visit of the claim
does not change the claim. A claim that was Closed and goes back to Work In Progress loses its three resolution fields. A Cancelled claim is not touched. The
hook writes the claim directly, as ERPNext's visit does, since the person who completes a visit may not edit claims.

For a Maintenance Schedule row, Completed writes the Task's Completion Status and its Completed On date to the row's
`completion_status` and `actual_date`, as ERPNext's Maintenance Visit does. A Task that leaves Completed puts the row back to
Pending. A Task that never completed its row does not touch it, so a Maintenance Visit's result stays.

A correction of a Completed Task moves no status (`visits.refresh_result`). A new Completed On goes to its row's `actual_date`. A
new Work Done goes to the claim's `resolution_details` only when the claim is Closed and this Task is the one that closed it (the
claim's latest Fully Completed Task, by Completed On), so an older visit never overwrites the closing visit's text.

**The claim cannot be Cancelled while a Task of it is open** (a status other than Completed or Cancelled). A Warranty Claim is not
submittable, so ERPNext's own rule for visits never runs on it; a `validate` hook says the same for Tasks.

**Labor.** A technician logs time on the Task in a Timesheet. A **new** Timesheet row on a claim's Task is billable (`is_billable`)
unless the visit time is covered (`visits.default_billable`, a `before_validate` hook of Timesheet): the **Labor Item** of Support Settings is covered by its Warranty Component on the claim's Issue Date, by the same rule as a part line (`warranty_gate.labor_covered`). The approver's Coverage Override does not change it. It runs once, when the
row is new: after that save the person's choice stays. A Task with no claim keeps ERPNext's default. "Make Sales Invoice" on the claim adds the
billable rows to the invoice (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)).
