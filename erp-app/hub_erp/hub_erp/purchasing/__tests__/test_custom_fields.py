# License: MIT

import itertools
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import custom_fields as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "create_custom_fields") as create,
	):
		frappe.get_all.return_value = ["hub_erp_purchasing_section", "stock_warehouse"]
		frappe.get_meta.return_value.fields = [
			SimpleNamespace(fieldname=name)
			for name in ("fixed_email", "buying_price_list", "hub_erp_purchasing_section", "stock_warehouse")
		]
		yield SimpleNamespace(frappe=frappe, create=create)


def test_the_purchasing_section_goes_after_the_last_field_erpnext_declares(site):
	module.apply_custom_fields()
	fields = site.create.call_args.args[0][module.BUYING_SETTINGS]
	assert fields[0]["fieldname"] == "hub_erp_purchasing_section"
	assert fields[0]["insert_after"] == "buying_price_list"
	assert all(later["insert_after"] == earlier["fieldname"] for earlier, later in itertools.pairwise(fields))


def test_the_usage_section_of_item_goes_after_the_reorder_rules(site):
	module.apply_custom_fields()
	fields = site.create.call_args.args[0][module.ITEM]
	assert fields[0]["fieldname"] == "hub_erp_usage_section"
	assert fields[0]["insert_after"] == "reorder_levels"


def test_the_po_email_mark_is_one_select_on_contact_after_its_email(site):
	module.apply_custom_fields()
	(field,) = site.create.call_args.args[0][module.CONTACT]
	assert (field["fieldname"], field["fieldtype"], field["options"], field["insert_after"]) == (
		"purchase_order_email",
		"Select",
		"\nTo\nCC",
		"email_id",
	)


def test_the_supplier_email_list_fields_an_earlier_version_made_are_dropped(site):
	site.frappe.db.exists.side_effect = lambda doctype, name: name == "Supplier-po_email_to"
	module.apply_custom_fields()
	site.frappe.delete_doc.assert_called_once_with("Custom Field", "Supplier-po_email_to")


def test_a_site_without_the_retired_fields_drops_nothing(site):
	site.frappe.db.exists.return_value = False
	module.apply_custom_fields()
	site.frappe.delete_doc.assert_not_called()
