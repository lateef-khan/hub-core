# License: MIT
"""The tracking providers' secret keys. The company's `secrets/<env>.env` holds them (`ERPNEXT_TRACKING_*`), site setup
writes them into the site's config under `hub_erp_tracking_keys`, one key per provider name, and a provider reads its
own (`TrackingProvider.key`). The site's config never reaches a browser. An empty key turns its provider off.
"""

from collections.abc import Mapping

import frappe
from frappe.installer import update_site_config

CONFIG_KEY = "hub_erp_tracking_keys"
# The setting of each of Hub Core's providers, by the provider's name. A company app's own provider writes its key
# under its own name in its own setup step.
SETTINGS = {"EasyPost": "TRACKING_EASYPOST_API_KEY"}


def key_of(provider: str) -> str:
	return (frappe.conf.get(CONFIG_KEY) or {}).get(provider) or ""


def load_tracking_keys(environ: Mapping[str, str]) -> dict[str, str]:
	"""Each of Hub Core's providers with the key `environ` gives it; blank when it gives none."""
	return {provider: environ.get(setting, "").strip() for provider, setting in SETTINGS.items()}


def apply_tracking_keys(wanted: dict[str, str]) -> list[str]:
	"""Writes each provider's key into the site's config, and takes out a blank one. Another provider's key (a company
	app's) is left as it is. Returns the providers it changed."""
	saved = dict(frappe.conf.get(CONFIG_KEY) or {})
	changed = [provider for provider, key in wanted.items() if saved.get(provider, "") != key]
	if not changed:
		return []

	for provider in changed:
		if wanted[provider]:
			saved[provider] = wanted[provider]
		else:
			saved.pop(provider, None)

	update_site_config(CONFIG_KEY, saved)
	return changed
