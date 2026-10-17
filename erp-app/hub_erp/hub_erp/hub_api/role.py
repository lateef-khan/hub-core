# License: MIT

import frappe
from frappe.permissions import add_permission

from hub_erp.hub_api.rights import RIGHTS_BY_LEVEL, ROLE, wanted_rights


def ensure_role() -> None:
	"""Makes the role, with no desk access, and gives it its permission rows on User.

	The rows are one for each level in RIGHTS_BY_LEVEL. Each run sets the role's rights and its lack
	of desk access again, so a change made by hand does not last. A row of the role on anything but
	those levels of User is deleted. A row that is already there, made by hand or by an earlier run,
	is kept and not made again.
	"""
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 0}).insert()
	role = frappe.get_doc("Role", ROLE)
	if role.desk_access or role.disabled:
		role.desk_access = 0
		role.disabled = 0
		role.save()

	for permlevel in RIGHTS_BY_LEVEL:
		if not frappe.db.exists("Custom DocPerm", {"parent": "User", "role": ROLE, "permlevel": permlevel}):
			add_permission("User", ROLE, permlevel)
	for name in frappe.get_all("Custom DocPerm", filters={"role": ROLE}, pluck="name"):
		perm = frappe.get_doc("Custom DocPerm", name)
		if perm.parent != "User" or perm.permlevel not in RIGHTS_BY_LEVEL:
			# Not perm.delete(): DocPerm has a field called delete.
			frappe.delete_doc("Custom DocPerm", name)
			continue
		wanted = wanted_rights(perm.permlevel)
		if any(perm.get(right) != value for right, value in wanted.items()):
			perm.update(wanted)
			perm.save()
	frappe.clear_cache(doctype="User")
