# License: MIT
"""Tracking Settings, read as plain values. The Tracking Services table holds one row for each provider: its name, whether
it is enabled and its secret key, in the order the providers are asked (the way Geolocation Settings keeps its Address
services). This module is the one place that reads the keys, and a key never leaves the server."""

import frappe

SETTINGS = "Tracking Settings"
SERVICES_TABLE = "tracking_services"


def enabled_names() -> list[str]:
	"""The providers of the Tracking Services table that are enabled, in the table's order."""
	doc = frappe.get_cached_doc(SETTINGS)

	return [row.service for row in doc.get(SERVICES_TABLE) or [] if row.get("service") and row.get("enabled")]


def key_of(provider: str) -> str:
	"""The key of the enabled row of `provider`; blank when it has no such row or no key."""
	doc = frappe.get_cached_doc(SETTINGS)
	row = next(
		(
			row
			for row in doc.get(SERVICES_TABLE) or []
			if row.get("service") == provider and row.get("enabled")
		),
		None,
	)

	return (row.get_password("api_key", raise_exception=False) or "") if row else ""
