# License: MIT
"""The Hub's API user and its key.

The hub program's desk feature reads users with the user's key and secret (`OPENWEBUI_DESK_ERP_API_KEY`
and `OPENWEBUI_DESK_ERP_API_SECRET` in the Hub's settings). When the pair setup is given is not the
user's, this makes a new pair; any old pair stops working.
"""

from collections.abc import Mapping

import frappe
from frappe.utils.password import get_decrypted_password

from hub_erp.access.hub_roles import HUB_API_ROLE, HUB_API_USER, ensure_hub_api_role
from hub_erp.access.role_user import ensure_role_user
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
	ensure_hub_api_role()
	ensure_role_user(HUB_API_USER, "Hub", HUB_API_ROLE)

	user = frappe.get_doc("User", HUB_API_USER)
	if (
		known
		and user.api_key == known.key
		and known.secret == get_decrypted_password("User", HUB_API_USER, "api_secret", raise_exception=False)
	):
		return None
	pair = ApiPair(frappe.generate_hash(length=32), frappe.generate_hash(length=32))
	user.api_key = pair.key
	user.api_secret = pair.secret
	user.save()
	return pair
