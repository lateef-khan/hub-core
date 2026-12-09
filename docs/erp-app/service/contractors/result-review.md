# Result review

**Result review** (`review.py`, `review_notification.py`; the word is in the [glossary](../../../../GLOSSARY.md)). A contractor's Finish does not complete the job. It leaves the Task in the
status **Pending Review**, with the finish day as Completed On and a **Review Date** three days later (`finish_rules.REVIEW_DAYS`). A staff technician has no review: `phone_visit.complete_visit` still completes the visit.
The claim moves nothing while the job waits. The ERP's daily job turns a Pending Review Task Overdue once its Review Date has passed and its planned end is behind it; such a Task, which still has a Review Date, is
reviewed the same way (`visits.waiting`). While a job waits, Field Service shows it as "Waiting for review", locked, with the result the contractor sent.

The office reviews on the Task. Each button needs the right to write the Task (the ERP gives it to the role Projects User; a company narrows it in Role Permissions):

- **Approve result** asks for the hours on site, starting from the contractor's. The Task is Completed with the contractor's result and finish day, and the approver as Completed By; the Task's hooks then close the claim and its Issue.
  The hours are written back to the Task, and, for the hourly pay types, they become the quantity of the Purchase Order's Labor hour line, with Update Items (`purchase_order.change_labor_hours`, run as
  Administrator). An order that is not submitted or has no Labor hour line is left alone, and the timeline says so. An hourly job with no hours is not approved.
- **Send back** needs a note. The Task goes back to Working with the note in **Review Note**, and the claim to Work In Progress. The note is a field, not only a comment, because Field Service and the Notification read it;
  the timeline also keeps every note. The contractor sees the note above the job, finds the earlier result in the Finish form (the customer's signature is kept, so the customer does not sign again), and finishes it
  again. There is no limit on rounds.
- **Undo approval** (on a Completed contractor job) puts it back to Pending Review, on its finish day, until a Purchase Invoice that is not cancelled exists for its Purchase Order. A claim the approval closed is open again. A claim another visit closed stays Closed, and the Task's timeline says so.
- **Several visits on one claim.** The claim follows the visit that finished last (the latest Completed On, see [Visits](../visit.md)), not the one the office approved last. A visit approved after a later-finished one leaves the claim as that visit set it, whether the later one was Partially or Fully Completed.
- A contractor job the office moves out of review by hand on the Task form (for example to Working) loses its Review Date, so it is an open job again and stays one when the ERP later turns it Overdue.

**Who is told.** Three ordinary Notifications on the Task are made once (`review_notification.py`, like the offer ones; a company edits, turns off or deletes them and they are not made again):

| Notification | Channel, to | State | When |
| --- | --- | --- | --- |
| Contractor result to review | Email, to the CC a company sets (a shared inbox) | off | A contractor Task (Contractor is set) becomes Pending Review; a project Task does not send it. Hub Core names no company, so it is made with an empty CC and turned off: **type your shared inbox address in the CC of its Recipients, then turn it on** |
| Result sent back | Email, to `contractor_email`, with the office's note | on | The Task goes to Working with a Review Note |
| Result approved | Email, to `contractor_email` | off | The Task becomes Completed. A company turns it on |

A site that already made a Notification keeps it as it is. Until the shared inbox is set, the Service Desk's "Results to review" list is the way to find results. Subjects stay under 140 characters.

**Results to review** is a shortcut on the Service Desk workspace (`service/desk/workspace.py`): the Task list, filtered to contractor Tasks (Contractor is set) that are Pending Review (or Overdue) and have a Review Date, with a count. The list shows
how long each has waited (its last change and its Review Date). A site that has the Service Desk workspace does not get the new shortcut: no migration code is shipped. Add it once by hand, in the
workspace editor (a Shortcut to the DocType Task, view List, filters Status in Pending Review, Overdue; Review Date is set; Contractor is set; count label "{} to review"), or in `bench --site <site> console`:

```python
import json, frappe
from hub_erp.service.desk.workspace import RESULTS_TO_REVIEW as row, WORKSPACE

ws = frappe.get_doc("Workspace", WORKSPACE)
ws.append("shortcuts", row)
blocks = json.loads(ws.content or "[]")
at = next(
	(i + 1 for i, b in enumerate(blocks) if b["data"].get("shortcut_name") == "Visits that need a person"),
	len(blocks),
)
blocks.insert(
	at,
	{
		"id": "shortcut-results-to-review",
		"type": "shortcut",
		"data": {"shortcut_name": row["label"], "col": 4},
	},
)
ws.content = json.dumps(blocks)
ws.save(ignore_permissions=True)
frappe.db.commit()
```
