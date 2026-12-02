# License: MIT
"""The tax providers an installed app lists in its hooks.py, so Hub ERP knows none of them by name:

	hub_erp_tax_providers = {"Avalara": "hub_erp.tax_service.providers.avalara.Avalara"}

A provider is a `TaxProvider` subclass that is built with the `ProviderSettings` of Tax Service Settings.
"""

import frappe
from frappe import _

from hub_erp.tax_service.provider import TaxProvider
from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

HOOK = "hub_erp_tax_providers"


def provider_names() -> list[str]:
	"""The names Tax Service Settings offers in its Provider list."""
	return sorted(frappe.get_hooks(HOOK))


def build_provider(name: str, settings: ProviderSettings) -> TaxProvider:
	"""The provider listed under `name`, built with `settings`."""
	paths = frappe.get_hooks(HOOK).get(name)
	if not paths:
		raise TaxServiceError(_("{0} is not a tax provider an installed app lists.").format(name))
	# An app that lists a name another app also lists comes later, and the last one wins, as the framework's hooks do.
	return frappe.get_attr(paths[-1])(settings)
