# License: MIT
"""The check when Geolocation Settings is saved (its `validate` hook in hooks.py): a row of the Address services table
whose service needs an API key and has none is refused, since it could never answer, and so is no fallback.

The framework checks a field's "mandatory depends on" only in the browser, and the services that need a key come from the
installed apps (registry.py), so the check is here."""

import frappe
from frappe import _

from hub_erp.geolocation import registry
from hub_erp.geolocation.settings import SERVICES_TABLE


def validate(doc, method=None) -> None:
	for row in doc.get(SERVICES_TABLE) or []:
		found = registry.service_class(row.get("service") or "")
		# A saved key reads as asterisks here, a new one as typed, a removed one as blank.
		if found and found.needs_key and not row.get("api_key"):
			frappe.throw(
				_("Row {0}: {1} needs an API key. Add its key, or delete the row.").format(
					row.idx, row.service
				)
			)
