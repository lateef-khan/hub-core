# License: MIT

import frappe

from hub_erp.service.agent_access.rights import ROLE, USER


def ensure_user() -> bool:
	"""Makes the agent's user, or sets its one role and its enabled flag again. True when it changed.

	It makes no API key: someone who may use the agent makes one in the user's form (API Access).
	"""
	if not frappe.db.exists("User", USER):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": USER,
				"first_name": "Hub Agent",
				"send_welcome_email": 0,
				"roles": [{"role": ROLE}],
			}
		).insert()
		return True

	user = frappe.get_doc("User", USER)
	if [row.role for row in user.roles] == [ROLE] and user.enabled:
		return False
	user.set("roles", [{"role": ROLE}])
	user.enabled = 1
	user.save()
	return True
