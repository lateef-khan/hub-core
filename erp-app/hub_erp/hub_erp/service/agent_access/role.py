# License: MIT

import frappe
from frappe.permissions import add_permission

from hub_erp.service.agent_access.rights import RIGHTS_BY_DOCTYPE, ROLE, wanted_rights


def ensure_role() -> list[str]:
	"""Makes the role, with no desk access, and gives it its permission row on each DocType of the rights
	table that the site has. Returns what it changed.

	Each run sets the role's rights and its lack of desk access again, so a change made by hand to one of
	those rows does not last. A row on any other DocType, such as one a company app adds, is left alone.
	"""
	changed = []
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 0}).insert()
		changed.append(ROLE)
	role = frappe.get_doc("Role", ROLE)
	if role.desk_access or role.disabled:
		role.desk_access = 0
		role.disabled = 0
		role.save()
		changed.append(ROLE)

	for doctype in RIGHTS_BY_DOCTYPE:
		if not frappe.db.exists("DocType", doctype):
			continue
		row = {"parent": doctype, "role": ROLE, "permlevel": 0, "if_owner": 0}
		if not frappe.db.exists("Custom DocPerm", row):
			add_permission(doctype, ROLE, 0)
		perm = frappe.get_doc("Custom DocPerm", row)
		wanted = wanted_rights(doctype)
		if any(perm.get(right) != value for right, value in wanted.items()):
			perm.update(wanted)
			perm.save()
			changed.append(doctype)
			frappe.clear_cache(doctype=doctype)
	return changed
