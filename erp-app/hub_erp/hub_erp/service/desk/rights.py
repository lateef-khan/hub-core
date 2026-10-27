# License: MIT
"""The rights a person at the case screen needs and ERPNext does not give, on ERPNext's `Support Team`, the role that works
Issues.

- **Support Settings, read.** ERPNext lets only System Manager read it, and its Issue form reads two of its fields as it
  opens (`issue.js`, `onload`), so every Issue that anyone else opens shows "No permission for Support Settings".
- **Serial No, read, write and create.** ERPNext lets only Stock Manager and Item Manager make one, so the person who takes
  a call cannot register the customer's unit (the Service Agent's Stock User only reads it).

They are setup data, made once (the site default `MADE`): a company that takes a right away in Role Permissions Manager
keeps it taken away. A row is a Custom DocPerm, as Role Permissions Manager makes one; from then on Frappe reads that
DocType's rights from its Custom DocPerms, which the first one copies from ERPNext's own.
"""

import frappe
from frappe.permissions import add_permission

ROLE = "Support Team"
GRANTS = {
	"Support Settings": ("read",),
	"Serial No": ("read", "write", "create"),
}
MADE = "hub_erp_support_team_rights_made"


def apply_support_team_rights() -> list[str]:
	"""Gives `Support Team` the rights of `GRANTS` it lacks, once. Returns the DocTypes it changed."""
	if frappe.db.get_default(MADE) or not frappe.db.exists("Role", ROLE):
		return []
	changed = [doctype for doctype, rights in GRANTS.items() if grant(doctype, rights)]
	frappe.db.set_default(MADE, "1")
	return changed


def grant(doctype: str, rights: tuple[str, ...]) -> bool:
	"""Adds the rights to the role's row on the DocType, making the row when there is none. Takes no right away."""
	if not frappe.db.exists("DocType", doctype):
		return False
	row = {"parent": doctype, "role": ROLE, "permlevel": 0, "if_owner": 0}
	made = not frappe.db.exists("Custom DocPerm", row)
	if made:
		add_permission(doctype, ROLE, 0)
	perm = frappe.get_doc("Custom DocPerm", row)
	missing = {right: 1 for right in rights if not perm.get(right)}
	if missing:
		perm.update(missing)
		perm.save()
	if made or missing:
		frappe.clear_cache(doctype=doctype)
	return made or bool(missing)
