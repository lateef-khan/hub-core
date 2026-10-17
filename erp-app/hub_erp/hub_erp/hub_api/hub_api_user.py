# License: MIT
"""The Hub's API user and its key.

The Hub calls ERPNext with the user's key and secret (`Auth__Erp__ApiKey` and `Auth__Erp__ApiSecret`
in the Hub's settings). When the pair setup is given is not the user's, this makes a new pair; any old
pair stops working.
"""

from collections.abc import Mapping

import frappe
from frappe.utils.password import get_decrypted_password

from hub_erp.hub_api.rights import ROLE, USER
from hub_erp.hub_api.role import ensure_role
from hub_erp.hub_api.types.api_pair import ApiPair


def load_known_pair(environ: Mapping[str, str]) -> ApiPair | None:
	"""The pair secrets/<env>.env holds now (HUB_API_KEY, HUB_API_SECRET), or None when it holds none."""
	key = environ.get("HUB_API_KEY", "")
	secret = environ.get("HUB_API_SECRET", "")
	return ApiPair(key, secret) if key and secret else None


def ensure_hub_api_user(known: ApiPair | None) -> ApiPair | None:
	"""Makes the role and the user, and returns a new pair when `known` is not the user's.

	Each run sets the user's one role and its enabled flag again.
	"""
	ensure_role()
	if not frappe.db.exists("User", USER):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": USER,
				"first_name": "Hub",
				"send_welcome_email": 0,
				"roles": [{"role": ROLE}],
			}
		).insert()

	user = frappe.get_doc("User", USER)
	if [row.role for row in user.roles] != [ROLE] or not user.enabled:
		user.set("roles", [{"role": ROLE}])
		user.enabled = 1
		user.save()

	if (
		known
		and user.api_key == known.key
		and known.secret == get_decrypted_password("User", USER, "api_secret", raise_exception=False)
	):
		return None
	pair = ApiPair(frappe.generate_hash(length=32), frappe.generate_hash(length=32))
	user.api_key = pair.key
	user.api_secret = pair.secret
	user.save()
	return pair
