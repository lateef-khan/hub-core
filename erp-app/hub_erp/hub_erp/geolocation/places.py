# License: MIT
"""A service's place, cleaned (normalize.py), with the Country found in the ERP's own Country list and the state found in
Hub Core's list of states and provinces (state_list/)."""

import frappe

from hub_erp.geolocation.normalize import normalize
from hub_erp.geolocation.types.place import Place
from hub_erp.state_list.lookup import state_code

COUNTRY = "Country"


def cleaned(service: str, place: Place) -> Place:
	return normalize(place, service, erpnext_country, state_code)


def erpnext_country(code: str, name: str) -> str:
	"""The ERP's name of the country with the 2-letter `code` (its Country list keeps the code in lower case), else of
	the one named `name`; blank when neither is there."""
	if code:
		found = frappe.db.get_value(COUNTRY, {"code": code.lower()}, "name", cache=True)
		if found:
			return found

	if name and frappe.db.exists(COUNTRY, name, cache=True):
		return name

	return ""
