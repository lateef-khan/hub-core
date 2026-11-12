# License: MIT
"""The rights a person at the case screen needs and ERPNext does not give, on ERPNext's `Support Team`, the role that works
Issues.

- **Support Settings, read.** ERPNext lets only System Manager read it, and its Issue form reads two of its fields as it
  opens (`issue.js`, `onload`), so every Issue that anyone else opens shows "No permission for Support Settings".
- **Serial No, read, write and create.** ERPNext lets only Stock Manager and Item Manager make one, so the person who takes
  a call cannot register the customer's unit (the Service Agent's Stock User only reads it).
- **Customer, read, write and create.** ERPNext lets only Sales User and Sales Master Manager make one, so the person who
  takes a call from a new caller cannot make the customer. The role has no right on Customer at all in ERPNext, so it gets all three.
- **Customer Group and Territory, read.** The Customer form's two Link fields list only what the user may read, and ERPNext
  gives both to Sales User and others, not to Support Team, so the person who makes a customer could not pick either.

Address and Contact need no row: Frappe gives both to the role `All` (read, write and create), so every user may make one.
Delete, submit and the accounting rights are not given.

They are setup data, made once for each DocType: a company that takes a right away in Role Permissions Manager keeps it
taken away. A row is a Custom DocPerm, as Role Permissions Manager makes it; from then on Frappe reads that DocType's rights
from its Custom DocPerms, which the first one copies from ERPNext's own.

Each DocType has its own marker (a site default), so a right added to `GRANTS` later reaches a site that already ran an earlier
version. The first version had one marker for Support Settings and Serial No (`LEGACY_MADE`); a site that holds it is taken to
have done those two and gets the others on its next migrate.
"""

import frappe
from frappe.permissions import add_permission

ROLE = "Support Team"
GRANTS = {
	"Support Settings": ("read",),
	"Serial No": ("read", "write", "create"),
	"Customer": ("read", "write", "create"),
	"Customer Group": ("read",),
	"Territory": ("read",),
}
# The one site default of the first version, set once for the two DocTypes it knew.
LEGACY_MADE = "hub_erp_support_team_rights_made"
LEGACY_DOCTYPES = ("Support Settings", "Serial No")


def made_marker(doctype: str) -> str:
	"""The site default that holds that the DocType's rights were given."""
	return f"hub_erp_support_team_rights_{frappe.scrub(doctype)}_made"


def apply_support_team_rights() -> list[str]:
	"""Gives `Support Team` the rights of `GRANTS` it lacks, once for each DocType. Returns the DocTypes it changed."""
	if not frappe.db.exists("Role", ROLE):
		return []

	legacy_done = bool(frappe.db.get_default(LEGACY_MADE))
	changed = []
	for doctype, rights in GRANTS.items():
		marker = made_marker(doctype)
		if frappe.db.get_default(marker) or (legacy_done and doctype in LEGACY_DOCTYPES):
			continue
		if not frappe.db.exists("DocType", doctype):
			continue

		if grant(doctype, rights):
			changed.append(doctype)
		frappe.db.set_default(marker, "1")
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
