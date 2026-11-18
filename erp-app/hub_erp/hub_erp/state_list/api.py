# License: MIT
"""The drop-down's list, for the Desk and the shop's checkout: one country's states and provinces."""

import frappe
from frappe.rate_limiter import rate_limit

from hub_erp.state_list import lookup
from hub_erp.state_list.states import options

CALLS_PER_HOUR = 600


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=CALLS_PER_HOUR, seconds=60 * 60)
def states(country: str) -> list[dict]:
	"""`[{"value": "TX", "label": "Texas"}, ...]` for a Country (its name, as Address stores it), in name order. The list
	is public reference data, so a guest of the shop may read it. A country with no code or no rows gives `[]`."""
	code = lookup.country_code(country)

	return options(lookup.rows_for(code), code) if code else []
