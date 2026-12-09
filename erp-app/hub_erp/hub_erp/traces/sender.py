"""The trace sender: the ERP user the ERP app's Alloy signs in as, to post the stack's spans to `receive` (outside.py).

Its one role has no desk access and no rights on any document: `receive` is the one method that lets it in. Site setup
keeps the user while `ERPNEXT_OTEL_RECEIVER` is true and turns it off otherwise. Its key and secret are
`ERPNEXT_OTEL_AUTH` in secrets/<env>.env, as the `Authorization` value Alloy sends.
"""

from collections.abc import Mapping

import frappe

from hub_erp.access.role_user import ensure_role_user, new_pair_unless_known
from hub_erp.access.roles import ensure_own_role
from hub_erp.hub_api.types.api_pair import ApiPair

SENDER_ROLE = "Hub Trace Sender"
SENDER_USER = "hub-traces@erp.invalid"
ON_KEY = "OTEL_RECEIVER"
AUTH_KEY = "OTEL_AUTH"


def sender_on(environ: Mapping[str, str]) -> bool:
	return environ.get(ON_KEY, "") == "true"


def load_sender_pair(environ: Mapping[str, str]) -> ApiPair | None:
	"""The pair secrets/<env>.env holds now, or None when it holds none."""
	return ApiPair.from_token_line(environ.get(AUTH_KEY, ""))


def ensure_sender(known: ApiPair | None) -> ApiPair | None:
	"""Makes the role and the user, and returns a new pair when `known` is not the user's."""
	ensure_own_role(SENDER_ROLE, desk_access=False)
	ensure_role_user(SENDER_USER, "Hub Traces", SENDER_ROLE)
	return new_pair_unless_known(SENDER_USER, known)


def turn_off_sender() -> bool:
	"""Turns the user off, so its key stops working. Returns whether it changed the user."""
	if not frappe.db.exists("User", SENDER_USER):
		return False

	user = frappe.get_doc("User", SENDER_USER)
	if not user.enabled:
		return False

	user.enabled = 0
	user.save()
	return True
