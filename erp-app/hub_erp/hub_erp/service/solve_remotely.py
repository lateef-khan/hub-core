# License: MIT
"""Solved remotely: a case that needs no item and no visit.

`solve` closes the Issue with what solved it: a Resolution Type (the company's own list, `resolution_types.py`) and the
text, written to the Issue's Resolution Details. A case that has open work (a Warranty Claim or an RMA that is not over)
is not solved this way: that work closes it (`claims.resolve_issue`).
"""

import frappe
from frappe import _
from frappe.utils import escape_html

from hub_erp.service import claims

ISSUE = "Issue"
RESOLUTION_TYPE = "Resolution Type"
CLOSED = "Closed"
RESOLVED = "Resolved"


@frappe.whitelist(methods=["POST"])
def solve(issue: str, resolution: str, resolution_type: str | None = None) -> dict:
	"""Writes `resolution` (and the `resolution_type`, when one is named) on the Issue and closes it. Returns the `issue` and its
	`status`."""
	text = (resolution or "").strip()
	if not text:
		frappe.throw(_("Say what solved it."))
	case = frappe.get_doc(ISSUE, issue)
	case.check_permission("write")
	if case.status in (CLOSED, RESOLVED):
		frappe.throw(_("{0} is {1}.").format(issue, _(case.status)))
	if claims.has_open_work(issue, "", ""):
		frappe.throw(_("{0} has work that is not over. Finish or cancel it first.").format(issue))
	if resolution_type:
		_check_type(resolution_type)
	case.update(
		{
			"status": CLOSED,
			"resolution_details": escape_html(text),
			"resolution_type": resolution_type or None,
		}
	)
	case.save()
	return {"issue": case.name, "status": case.status}


def _check_type(resolution_type: str) -> None:
	disabled = frappe.db.get_value(RESOLUTION_TYPE, resolution_type, "disabled")
	if disabled is None:
		frappe.throw(_("{0} is not a Resolution Type.").format(resolution_type))
	if disabled:
		frappe.throw(_("{0} is disabled.").format(resolution_type))
