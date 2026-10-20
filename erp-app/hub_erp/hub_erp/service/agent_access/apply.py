# License: MIT
"""Sets up the AI agent's access on every install and migrate of hub_erp (`hooks.py`): its role and rights, its
user, the review Workflows of Warranty Claim and Task, and Track Changes where ERPNext has it off.

It does nothing on a site without ERPNext: the DocTypes are ERPNext's. A second run changes nothing.
"""

import frappe

from hub_erp.service.agent_access.role import ensure_role
from hub_erp.service.agent_access.track_changes import apply_track_changes
from hub_erp.service.agent_access.user import ensure_user
from hub_erp.service.agent_access.workflows import apply_workflows

ERPNEXT_APP = "erpnext"


def apply_agent_access() -> list[str]:
	"""Returns what it changed, one line for each part; a second run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	changed = []
	if rights := ensure_role():
		changed.append(f"rights of the Hub Agent role on {', '.join(rights)}")
	if ensure_user():
		changed.append("the Hub Agent user")
	if workflows := apply_workflows():
		changed.append(f"review Workflows of {', '.join(workflows)}")
	if tracked := apply_track_changes():
		changed.append(f"Track Changes on {', '.join(tracked)}")
	return changed
