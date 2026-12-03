# License: MIT
"""Tracking Settings, read as plain values. The Tracking Services table holds one row for each provider: its name and
its secret key, in the order the providers are asked (the way Geolocation Settings keeps its Address services). An
admin removes a row to turn its provider off. This module is the one place that reads the keys, and a key never leaves
the server."""

import frappe

SETTINGS = "Tracking Settings"
SERVICES_TABLE = "tracking_services"


def service_names() -> list[str]:
	"""The providers of the Tracking Services table, in the table's order."""
	doc = frappe.get_cached_doc(SETTINGS)

	return [row.service for row in doc.get(SERVICES_TABLE) or [] if row.get("service")]


def key_of(provider: str) -> str:
	"""The key of the row of `provider`; blank when it has no row or no key."""
	doc = frappe.get_cached_doc(SETTINGS)
	row = next((row for row in doc.get(SERVICES_TABLE) or [] if row.get("service") == provider), None)

	return (row.get_password("api_key", raise_exception=False) or "") if row else ""
