# License: MIT
"""One way to make a role: Hub Core's own roles, kept as Hub Core needs them, and the company's sign-in roles, made
when the site lacks them."""

from collections.abc import Iterable

import frappe


def ensure_own_role(name: str, desk_access: bool) -> bool:
	"""Makes the role when the site lacks it. Each run sets its desk access again and turns it back on, so a change
	made by hand does not last. Returns whether it changed the role."""
	made = False
	if not frappe.db.exists("Role", name):
		frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": int(desk_access)}).insert()
		made = True

	role = frappe.get_doc("Role", name)
	if bool(role.desk_access) == desk_access and not role.disabled:
		return made

	role.desk_access = int(desk_access)
	role.disabled = 0
	role.save()
	return True


def make_missing_roles(names: Iterable[str]) -> list[str]:
	"""Makes each of `names` that the site lacks. A role that is there, such as ERPNext's own Support Team, is left as
	it is. Returns the roles it made."""
	made = []
	for name in names:
		if not frappe.db.exists("Role", name):
			# desk_access: a user with only these roles is still a System User, so they reach the Apps screen.
			frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(
				ignore_permissions=True
			)
			made.append(name)
	return made
