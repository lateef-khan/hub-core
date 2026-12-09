"""One way to keep a service user that has exactly one role: the AI agent's, the Hub's API user, the AI tools'
read user and the trace sender."""

import frappe
from frappe.utils.password import get_decrypted_password

from hub_erp.hub_api.types.api_pair import ApiPair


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


def new_pair_unless_known(email: str, known: ApiPair | None) -> ApiPair | None:
	"""Gives the user a new API key and secret, and returns them, unless `known` is its pair now. Any old pair stops
	working."""
	user = frappe.get_doc("User", email)
	if (
		known
		and user.api_key == known.key
		and known.secret == get_decrypted_password("User", email, "api_secret", raise_exception=False)
	):
		return None

	pair = ApiPair(frappe.generate_hash(length=32), frappe.generate_hash(length=32))
	user.api_key = pair.key
	user.api_secret = pair.secret
	user.save()
	return pair
