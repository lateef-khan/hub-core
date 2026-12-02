# License: MIT
"""The framework's own address search, the "New Address" dialog the framework opens from a Customer or Supplier when "Enable Address
Autocompletion" is on (`frappe.ui.AddressAutocompleteDialog`). Its one server call is overridden
(`override_whitelisted_methods` in hooks.py), so it asks Hub ERP's address services in their order, with their fallback,
in place of the framework's own Geoapify, HERE and Nominatim code.

It answers as the framework's call does: a list of {"label", "value"}, `value` being the JSON of the Address fields the dialog
saves.
"""

import json

import frappe
from frappe.rate_limiter import rate_limit

from hub_erp.geolocation.autocomplete import api, suggestions


@frappe.whitelist()
@rate_limit(limit=api.CALLS_PER_PERSON, seconds=api.WINDOW_SECONDS, user_based=True, ip_based=False)
@rate_limit(limit=api.CALLS_PER_NETWORK, seconds=api.WINDOW_SECONDS, endpoint=api.NETWORK_LIMIT)
def autocomplete(txt: str) -> list[dict]:
	found = suggestions.suggest(txt)["places"]

	return [
		{"label": f"{row['main']}, {row['sub']}", "value": json.dumps(fields)}
		for row in found
		if (fields := suggestions.pick(row["id"], txt))
	]
