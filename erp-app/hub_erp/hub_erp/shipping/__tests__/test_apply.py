# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import apply as module


@pytest.fixture
def site():
	defaults = {}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "apply_custom_fields") as fields,
		mock.patch.object(module, "apply_layouts", return_value=["Ship queue: Ready"]),
		mock.patch.object(module, "apply_pick_list_format", return_value=["Pick List Barcode"]),
		mock.patch.object(module, "refresh_open_orders") as refresh,
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext"]
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		yield frappe, fields, refresh


def test_the_first_run_gives_the_open_orders_their_stage_once(site):
	_frappe, fields, refresh = site
	assert module.apply_shipping() == [
		"Ship queue: Ready",
		"Pick List Barcode",
		"ship_stage of open Sales Orders",
	]
	module.apply_shipping()
	fields.assert_called()
	refresh.assert_called_once()


def test_a_site_without_erpnext_is_left_alone(site):
	frappe, fields, _refresh = site
	frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_shipping() == []
	fields.assert_not_called()
