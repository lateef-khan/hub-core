# License: MIT

from unittest import mock

import pytest

from hub_erp.barcodes import apply as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "ensure_document") as ensure_document,
		mock.patch.object(module, "apply_label_formats", return_value=["Part Label", "Bin Label"]),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext"]
		ensure_document.return_value = "created"
		yield frappe, ensure_document


def test_a_new_site_gets_an_off_checkbox_on_stock_settings_and_the_label_formats(site):
	_frappe, ensure_document = site
	assert module.apply_barcodes() == ["Stock Settings.barcode_from_item_code", "Part Label", "Bin Label"]
	name, values = ensure_document.call_args.args[1:]
	assert name == "Stock Settings-barcode_from_item_code"
	assert (values["dt"], values["fieldtype"], values["default"]) == ("Stock Settings", "Check", "0")


def test_a_second_run_makes_the_checkbox_no_more(site):
	_frappe, ensure_document = site
	ensure_document.return_value = None
	assert module.apply_barcodes() == ["Part Label", "Bin Label"]


def test_a_site_without_erpnext_is_left_alone(site):
	frappe, ensure_document = site
	frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_barcodes() == []
	ensure_document.assert_not_called()
