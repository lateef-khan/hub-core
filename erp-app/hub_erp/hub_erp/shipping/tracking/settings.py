# License: MIT
"""Tracking Settings, read as plain values. The Tracking Services table holds one row for each provider: its name, its
secret key, a second secret for a provider that needs one (FedEx), and its environment, in the order the providers are
asked (the way Geolocation Settings keeps its Address services). An admin removes a row to turn its provider off. This
module is the one place that reads the secrets, and a secret never leaves the server."""

import frappe

SETTINGS = "Tracking Settings"
SERVICES_TABLE = "tracking_services"
SANDBOX = "Sandbox"


def service_names() -> list[str]:
	"""The providers of the Tracking Services table, in the table's order."""
	doc = frappe.get_cached_doc(SETTINGS)

	return [row.service for row in doc.get(SERVICES_TABLE) or [] if row.get("service")]


def key_of(provider: str) -> str:
	"""The key of the row of `provider`; blank when it has no row or no key."""
	return _password(provider, "api_key")


def secret_of(provider: str) -> str:
	"""The Secret Key of the row of `provider`; blank when it has no row or no secret."""
	return _password(provider, "secret_key")


def is_sandbox(provider: str) -> bool:
	"""True when the row of `provider` asks for the provider's test server."""
	found = _row(provider)

	return bool(found) and found.get("environment") == SANDBOX


def _password(provider: str, fieldname: str) -> str:
	found = _row(provider)

	return (found.get_password(fieldname, raise_exception=False) or "") if found else ""


def _row(provider: str):
	doc = frappe.get_cached_doc(SETTINGS)

	return next((row for row in doc.get(SERVICES_TABLE) or [] if row.get("service") == provider), None)
