# License: MIT
"""The user the company's AI tools read ERPNext as, and its key.

The user has one role, "Hub AI Reader", with desk access (the ERPNext MCP endpoint needs it) and no DocType
permission rows. Desk access makes it a System User, so Frappe also gives it the automatic roles "All" and
"Desk User", and it can read what those roles may read. Check those reads on a test site before any agent
gets ERPNext's MCP tools with this key, because public agents use this user. More read rights are granted
later, one named need at a time. The tools call ERPNext with `Authorization: token <key>:<secret>`, kept as
`ERPNEXT_AI_READER_AUTH` in secrets/<env>.env. When the pair setup is given is not the user's, this makes a
new pair; any old pair stops working.
"""

from collections.abc import Mapping

import frappe
from frappe.utils.password import get_decrypted_password

from hub_erp.access.hub_roles import AI_READER_ROLE, AI_READER_USER, ensure_ai_reader_role
from hub_erp.access.role_user import ensure_role_user
from hub_erp.hub_api.types.api_pair import ApiPair

AUTH_SCHEME = "token "


def load_known_pair(environ: Mapping[str, str]) -> ApiPair | None:
	"""The pair secrets/<env>.env holds now (AI_READER_AUTH, `token <key>:<secret>`), or None when it holds none."""
	line = environ.get("AI_READER_AUTH", "")
	if not line.startswith(AUTH_SCHEME):
		return None

	key, _, secret = line.removeprefix(AUTH_SCHEME).partition(":")
	return ApiPair(key, secret) if key and secret else None


def ensure_ai_reader_user(known: ApiPair | None) -> ApiPair | None:
	"""Makes the role and the user, and returns a new pair when `known` is not the user's.

	Each run sets the role's desk access and the user's one role and enabled flag again. It adds no DocType
	permission row and removes none.
	"""
	ensure_ai_reader_role()
	ensure_role_user(AI_READER_USER, "Hub AI", AI_READER_ROLE)

	user = frappe.get_doc("User", AI_READER_USER)
	if (
		known
		and user.api_key == known.key
		and known.secret
		== get_decrypted_password("User", AI_READER_USER, "api_secret", raise_exception=False)
	):
		return None

	pair = ApiPair(frappe.generate_hash(length=32), frappe.generate_hash(length=32))
	user.api_key = pair.key
	user.api_secret = pair.secret
	user.save()
	return pair
