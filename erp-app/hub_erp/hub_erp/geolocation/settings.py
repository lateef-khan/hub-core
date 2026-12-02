# License: MIT
"""The framework's Geolocation Settings, with the fields Hub ERP adds there (custom_fields.py): the Address services table, in
order, "Geocode addresses", the Distance Unit and the map tiles. The framework's own "Enable Address Autocompletion" turns the
suggestions under address boxes on and off."""

import frappe
from frappe.utils import get_url

from hub_erp.geolocation.types.geolocation_settings import GeolocationSettings
from hub_erp.geolocation.types.service_settings import ServiceSettings

SETTINGS = "Geolocation Settings"
SERVICES_TABLE = "address_services"
KM = "km"


def read_settings() -> GeolocationSettings:
	doc = frappe.get_cached_doc(SETTINGS)
	lang = getattr(frappe.local, "lang", None) or ""
	user_agent = f"hub_erp geolocation (+{get_url()})"

	services = tuple(
		(
			row.service,
			ServiceSettings(
				api_key=row.get_password("api_key", raise_exception=False) or "",
				base_url=row.get("base_url") or "",
				lang=lang,
				user_agent=user_agent,
			),
		)
		for row in doc.get(SERVICES_TABLE) or []
		if row.get("service")
	)

	return GeolocationSettings(
		autocomplete=bool(doc.get("enable_address_autocompletion")),
		geocode_addresses=bool(doc.get("geocode_addresses")),
		services=services,
		hidden_credits=hidden_credits(doc),
		distance_unit=doc.get("distance_unit") or KM,
	)


def distance_unit() -> str:
	"""The unit the maps and the Contractor Explorer show distances in: "km" or "mi"."""
	return frappe.get_cached_doc(SETTINGS).get("distance_unit") or KM


def hidden_credits(doc=None) -> frozenset[str]:
	"""The services whose row has "Show Service Credit" off. A row saved before the switch existed shows its credit."""
	doc = doc or frappe.get_cached_doc(SETTINGS)

	return frozenset(
		row.service
		for row in doc.get(SERVICES_TABLE) or []
		if row.get("service") and row.get("show_credit") == 0
	)


def service_names() -> list[str]:
	"""The names in the Address services table, in order."""
	doc = frappe.get_cached_doc(SETTINGS)

	return [row.service for row in doc.get(SERVICES_TABLE) or [] if row.get("service")]
