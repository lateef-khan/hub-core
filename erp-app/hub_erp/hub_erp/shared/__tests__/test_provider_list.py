# License: MIT
"""On install and migrate, the provider lists of Tax Service Settings and Tracking Settings are written from the
hooks, the way the Address services list is. A live check of the same, on a site, is in
`tax_service/__tests__/test_live_tax_service.py` and `shipping/tracking/__tests__/test_live_tracking_settings.py`."""

from unittest import mock

import pytest

from hub_erp.shared import provider_list
from hub_erp.shipping import custom_fields as shipping_fields
from hub_erp.shipping.tracking import registry as tracking_registry
from hub_erp.tax_service import custom_fields as tax_fields
from hub_erp.tax_service import registry as tax_registry

HOOKS = {
	"hub_erp_tax_providers": {"Avalara": ["a.Avalara"], "Acme Tax": ["b.AcmeTax"]},
	"hub_erp_tracking_providers": {"EasyPost": ["a.EasyPost"], "Acme Track": ["b.AcmeTrack"]},
}


@pytest.fixture
def site():
	"""A site whose apps list two providers of each kind, with no Property Setters yet."""
	setters = {}

	def make(doctype, fieldname, prop, value, _kind):
		setters[(doctype, fieldname, prop)] = value

	def get_value(_doctype, where, _field):
		return setters.get((where["doc_type"], where["field_name"], where["property"]))

	with (
		mock.patch.object(provider_list, "frappe") as frappe,
		mock.patch.object(provider_list, "make_property_setter", side_effect=make) as made,
		mock.patch.object(tax_registry, "frappe") as tax_frappe,
		mock.patch.object(tracking_registry, "frappe") as tracking_frappe,
		mock.patch.object(tax_fields, "create_custom_fields"),
		mock.patch.object(shipping_fields, "create_custom_fields"),
	):
		frappe.db.get_value.side_effect = get_value
		tax_frappe.get_hooks.side_effect = HOOKS.get
		tracking_frappe.get_hooks.side_effect = HOOKS.get
		yield setters, made


def test_the_tax_provider_list_is_the_listed_names_with_an_empty_choice_first(site):
	setters, _made = site

	tax_fields.apply_custom_fields()

	assert setters[("Tax Service Settings", "provider", "options")] == "\nAcme Tax\nAvalara"


def test_the_tracking_service_list_is_the_listed_names(site):
	setters, _made = site

	shipping_fields.apply_custom_fields()

	assert setters[("Tracking Service", "service", "options")] == "Acme Track\nEasyPost"


def test_a_second_run_writes_nothing(site):
	_setters, made = site
	tax_fields.apply_custom_fields()
	shipping_fields.apply_custom_fields()
	made.reset_mock()

	tax_fields.apply_custom_fields()
	shipping_fields.apply_custom_fields()

	made.assert_not_called()
