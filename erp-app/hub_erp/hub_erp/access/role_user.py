# License: MIT
"""One way to keep a service user that has exactly one role: the AI agent's, the Hub's API user and the AI tools'
read user."""

import frappe


def ensure_role_user(email: str, first_name: str, role: str) -> bool:
	"""Makes the user with `role` as its one role and no welcome mail. Each run sets that one role and the enabled
	flag again, so a change made by hand does not last. Returns whether it changed the user."""
	made = False
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first_name,
				"send_welcome_email": 0,
				"roles": [{"role": role}],
			}
		).insert()
		made = True

	user = frappe.get_doc("User", email)
	if [row.role for row in user.roles] == [role] and user.enabled:
		return made

	user.set("roles", [{"role": role}])
	user.enabled = 1
	user.save()
	return True
