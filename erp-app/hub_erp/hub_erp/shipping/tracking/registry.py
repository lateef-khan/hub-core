# License: MIT
"""The tracking providers an installed app lists in its hooks.py, so Hub Core knows none of them by name:

	hub_erp_tracking_providers = {"EasyPost": "hub_erp.shipping.tracking.providers.easypost.EasyPost"}

A provider is a `TrackingProvider` subclass, built with no arguments. Tracking Settings offers the listed names and holds
each one's key (and its Secret Key, for a provider that needs one). The providers are asked in the order of its Tracking Services table, and only those with a row.
For a tracking number, the first one that is set up and tracks its carrier answers, so a company with two providers can
send each carrier to one of them; with none, the answer is the carrier's link only.
"""

import frappe

from hub_erp.shipping.tracking import settings
from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.types.carrier import Carrier

HOOK = "hub_erp_tracking_providers"


def listed() -> dict[str, list[str]]:
	found = frappe.get_hooks(HOOK)

	return found if isinstance(found, dict) else {}


def provider_names() -> list[str]:
	"""The names Tracking Settings offers in its Service list."""
	return sorted(listed())


def provider_class(name: str) -> type[TrackingProvider] | None:
	"""The class listed under `name`; None for a name no installed app lists."""
	paths = listed().get(name)

	# An app that lists a name another app also lists comes later, and the last one wins, as the framework's hooks do.
	return frappe.get_attr(paths[-1]) if paths else None


def needing_secret() -> set[str]:
	"""The listed names whose provider logs in with a Secret Key too, so Tracking Settings asks for one."""
	return {name for name in listed() if (found := provider_class(name)) and found.needs_secret}


def providers() -> list[TrackingProvider]:
	"""The providers with a row in Tracking Settings, built, in the table's order. A row whose name no app lists
	any more is passed over."""
	return [found() for name in settings.service_names() if (found := provider_class(name))]


def provider_for(carrier: Carrier | None) -> TrackingProvider | None:
	"""The provider that answers for `carrier`; None when no provider is set up for it."""
	return next(
		(provider for provider in providers() if provider.is_set_up() and provider.tracks(carrier)), None
	)
