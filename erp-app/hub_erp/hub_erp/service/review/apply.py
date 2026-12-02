# License: MIT
"""Sets up the review of an AI agent's drafts on every install and migrate of hub_erp (`hooks.py`) and in site setup:
the review Workflows of Warranty Claim and Task, and Track Changes where the ERP has it off.

It does nothing on a site without the ERP: the DocTypes are the ERP's. A second run changes nothing.
"""

import frappe

from hub_erp.service.review.track_changes import apply_track_changes
from hub_erp.service.review.workflows import apply_workflows

ERPNEXT_APP = "erpnext"


def apply_review() -> list[str]:
	"""Returns what it changed, one line for each part; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []

	changed = []
	if workflows := apply_workflows():
		changed.append(f"review Workflows of {', '.join(workflows)}")
	if tracked := apply_track_changes():
		changed.append(f"Track Changes on {', '.join(tracked)}")
	return changed
