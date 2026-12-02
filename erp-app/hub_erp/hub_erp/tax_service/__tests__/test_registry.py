# License: MIT
"""Providers are listed under `hub_erp_tax_providers` in an app's hooks.py: a name and the dotted path of a class.
The framework merges the lists of every installed app, so another app adds a provider without a change to Hub ERP."""

from unittest import mock

import pytest

from hub_erp.tax_service import registry as module
from hub_erp.tax_service.provider import TaxProvider
from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

SETTINGS = ProviderSettings("1", "k", "ACME", "Sandbox")


class OtherProvider(TaxProvider):
	def estimate(self, request): ...
	def commit(self, request): ...
	def void(self, document_code): ...
	def refund(self, request): ...


@pytest.fixture
def hooks():
	with mock.patch.object(module, "frappe") as frappe:
		# `get_hooks` gives each name a list, one entry per app that lists it.
		frappe.get_hooks.return_value = {
			"Avalara": ["hub_erp.tax_service.providers.avalara.Avalara"],
			"Other": ["other_app.tax.OtherProvider"],
		}
		frappe.get_attr.side_effect = lambda path: {"other_app.tax.OtherProvider": OtherProvider}[path]
		yield frappe


def test_the_names_are_every_listed_provider_in_order(hooks):
	assert module.provider_names() == ["Avalara", "Other"]
	hooks.get_hooks.assert_called_with("hub_erp_tax_providers")


def test_a_listed_provider_is_built_with_the_settings(hooks):
	provider = module.build_provider("Other", SETTINGS)

	assert isinstance(provider, OtherProvider)
	assert provider.settings is SETTINGS


def test_a_name_nobody_lists_is_a_tax_service_error(hooks):
	with pytest.raises(TaxServiceError, match="Nobody"):
		module.build_provider("Nobody", SETTINGS)
