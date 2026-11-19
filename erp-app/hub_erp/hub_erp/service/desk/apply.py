# License: MIT
"""Makes the front door of the service side on every install and migrate of hub_erp (`hooks.py`): the Service Desk
Workspace, the Document Links on Customer and Serial No, the search flags, the Serial No search fields, and the Issue's
full form for a new case. Roles, Role Profiles and the rights a role holds are a
company's choice, so Hub Core makes none (docs/erp-app/service/rights-by-screen.md).

It does nothing on a site without ERPNext: Issue, Warranty Claim, Task, Customer and Serial No are ERPNext's.
The Workspace and its cards are setup data, made once; the links and the flags are brought back
if they are gone. The Workspace is made by site setup (`site_setup/run.py`) or a migrate, not while hub_erp installs: the company app that replaces its
role rows (`access/choices.py`) installs after hub_erp. With none of the `service_desk` roles on the site it waits for
a later run.
"""

import frappe

from hub_erp.service.desk.document_links import apply_document_links
from hub_erp.service.desk.issue_form import apply_full_issue_form
from hub_erp.service.desk.search import apply_search
from hub_erp.service.desk.serial_search import apply_serial_search
from hub_erp.service.desk.workspace import desk_roles, make_workspace_and_cards

ERPNEXT_APP = "erpnext"
# A site default holding that the Workspace was made.
MADE = "hub_erp_service_desk_made"


def apply_service_desk() -> list[str]:
	"""The `after_install` and `after_migrate` hook for the front door. Returns what it made or changed; a second
	run returns none."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	changed = []
	if not frappe.flags.in_install and not frappe.db.get_default(MADE) and (roles := desk_roles()):
		changed += make_workspace_and_cards(roles)
		frappe.db.set_default(MADE, "1")

	changed += [f"Document Link {link}" for link in apply_document_links()]
	changed += [f"search index of {doctype}" for doctype in apply_search()]
	if apply_serial_search():
		changed.append("Serial No search fields")
	if apply_full_issue_form():
		changed.append("Issue full form")
	return changed
