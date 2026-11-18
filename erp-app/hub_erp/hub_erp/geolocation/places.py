# License: MIT
"""A service's place, cleaned (normalize.py), with the Country found in ERPNext's own Country list and the state found in
Hub Core's list of states and provinces (state_list/)."""

import frappe

from hub_erp.geolocation.normalize import normalize
from hub_erp.geolocation.types.place import Place
from hub_erp.state_list.lookup import rows_for
from hub_erp.state_list.states import resolve

COUNTRY = "Country"


def cleaned(service: str, place: Place) -> Place:
	return normalize(place, service, erpnext_country, erpnext_state)


def erpnext_country(code: str, name: str) -> str:
	"""ERPNext's name of the country with the 2-letter `code` (its Country list keeps the code in lower case), else of
	the one named `name`; blank when neither is there."""
	if code:
		found = frappe.db.get_value(COUNTRY, {"code": code.lower()}, "name", cache=True)
		if found:
			return found

	if name and frappe.db.exists(COUNTRY, name, cache=True):
		return name

	return ""


def erpnext_state(country_code: str, state: str) -> str | None:
	"""The code the list of states and provinces stores for `state` (a name or a code) in the country with the ISO
	`country_code`; None when the country's list has no one row for it."""
	return resolve(state, country_code, rows_for(country_code)) or None
