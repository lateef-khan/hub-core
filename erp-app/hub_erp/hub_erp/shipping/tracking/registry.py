# License: MIT
"""The tracking providers an installed app lists in its hooks.py, so Hub Core knows none of them by name:

	hub_erp_tracking_providers = {"EasyPost": "hub_erp.shipping.tracking.providers.easypost.EasyPost"}

A provider is a `TrackingProvider` subclass, built with no arguments. The providers are asked in the reverse of install
order, so a company app's own provider comes before Hub Core's. The first one that is set up and tracks the carrier
answers; with none, the answer is the carrier's link only.
"""

import frappe

from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.types.carrier import Carrier

HOOK = "hub_erp_tracking_providers"


def providers() -> list[TrackingProvider]:
	"""Every listed provider, built, the last installed app's first."""
	listed = frappe.get_hooks(HOOK)
	listed = listed if isinstance(listed, dict) else {}

	# An app that lists a name another app also lists comes later, and the last one wins, as the framework's hooks do.
	return [frappe.get_attr(paths[-1])() for paths in reversed(list(listed.values())) if paths]


def provider_for(carrier: Carrier | None) -> TrackingProvider | None:
	"""The provider that answers for `carrier`; None when no provider is set up for it."""
	return next(
		(provider for provider in providers() if provider.is_set_up() and provider.tracks(carrier)), None
	)
