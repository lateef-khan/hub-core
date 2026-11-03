# License: MIT
"""Makes the front door of the service side on every install and migrate of hub_erp (`hooks.py`): the Service Desk
Workspace, the Role Profiles "Service Agent", "Technician" and "Service Manager", the Document Links on Customer and Serial No, the search flags,
the Serial No search fields, the rights `Support Team` lacks, and the Issue's full form for a new case.

It does nothing on a site without ERPNext: Issue, Warranty Claim, Task, Customer and Serial No are ERPNext's.
The Workspace, its cards and the Role Profile are setup data, made once; the links and the flags are brought back
if they are gone.
"""

import frappe

from hub_erp.service.desk.document_links import apply_document_links
from hub_erp.service.desk.issue_form import apply_full_issue_form
from hub_erp.service.desk.rights import apply_support_team_rights
from hub_erp.service.desk.role_profile import (
	make_role_profile,
	make_service_manager_profile,
	make_technician_profile,
)
from hub_erp.service.desk.search import apply_search
from hub_erp.service.desk.serial_search import apply_serial_search
from hub_erp.service.desk.workspace import make_workspace_and_cards

ERPNEXT_APP = "erpnext"
# A site default holding that the Workspace and the Role Profile were made.
MADE = "hub_erp_service_desk_made"
# The same for the Role Profile "Technician", which came later: a site that already made the Workspace still gets it once.
TECHNICIAN_MADE = "hub_erp_technician_profile_made"
# The same for the Role Profile "Service Manager".
SERVICE_MANAGER_MADE = "hub_erp_service_manager_profile_made"


def apply_service_desk() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the front door. Returns what it made or changed; a second
	run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	changed = []
	if not frappe.db.get_default(MADE):
		changed += make_workspace_and_cards()
		if make_role_profile():
			changed.append("Role Profile Service Agent")
		frappe.db.set_default(MADE, "1")
	if not frappe.db.get_default(TECHNICIAN_MADE):
		if make_technician_profile():
			changed.append("Role Profile Technician")
		frappe.db.set_default(TECHNICIAN_MADE, "1")
	if not frappe.db.get_default(SERVICE_MANAGER_MADE):
		if make_service_manager_profile():
			changed.append("Role Profile Service Manager")
		frappe.db.set_default(SERVICE_MANAGER_MADE, "1")
	changed += [f"Document Link {link}" for link in apply_document_links()]
	changed += [f"search index of {doctype}" for doctype in apply_search()]
	if apply_serial_search():
		changed.append("Serial No search fields")
	changed += [f"Support Team rights on {doctype}" for doctype in apply_support_team_rights()]
	if apply_full_issue_form():
		changed.append("Issue full form")
	return changed
