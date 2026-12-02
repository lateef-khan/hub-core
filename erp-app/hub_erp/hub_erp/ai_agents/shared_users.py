# License: MIT
"""The two shared users the AI tools used before each agent had its own user (docs/erp-app/ai-agent-users.md).

Hub Core made them on every site up to v0.36.0: `hub-agent@erp.invalid` (role `Hub Agent`, it drafted records) and
`hub-ai@erp.invalid` (role `Hub AI Reader`, it read the ERP for the company's AI tools). Hub Core no longer makes or
uses them. Site setup turns each one off (Enabled unticked), so its key stops working. Its key, roles and the
records it made stay as they are, for the trail. Nothing in Hub Core turns them on again.
"""

import frappe

SHARED_USERS = ("hub-agent@erp.invalid", "hub-ai@erp.invalid")


def turn_off_shared_users() -> list[str]:
	"""Turns off each shared user that is on. Returns those users; a second run returns none."""
	turned_off = []
	for name in SHARED_USERS:
		if not frappe.db.get_value("User", name, "enabled"):
			continue

		user = frappe.get_doc("User", name)
		user.enabled = 0
		user.save()
		turned_off.append(name)

	return turned_off
