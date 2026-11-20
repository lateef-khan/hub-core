# License: MIT
"""An AI agent's own user for the live tests, as site setup makes it (`ai_agents/agent_users.py`), with the rights a
company app could give it (`hub_erp_agent_rights`). Only a live test imports this: it needs a bench."""

import frappe

from hub_erp.access.rights import grant
from hub_erp.ai_agents.identity import role_of, user_of

DRAFT = ("read", "write", "create")
READ = ("read",)


def make_agent(agent: str, rights: dict[str, tuple[str, ...]]) -> str:
	"""Makes the agent's role, with desk access and `rights` ({DocType: rights}), and its user. Returns the user."""
	role = role_of(agent)
	if not frappe.db.exists("Role", role):
		frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert()

	for doctype, names in rights.items():
		grant(doctype, role, 0, names)

	user = user_of(agent)
	if not frappe.db.exists("User", user):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": user,
				"first_name": role,
				"send_welcome_email": 0,
				"roles": [{"role": role}],
			}
		).insert()

	return user
