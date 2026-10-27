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


def test_the_fields_of_the_month_settings_are_deleted_where_a_site_still_has_them(site):
	site.frappe.db.exists.side_effect = lambda doctype, name: name != "Buying Settings-cover_months"
	module.apply_custom_fields()
	deleted = [call.args[1] for call in site.frappe.delete_doc.call_args_list]
	assert deleted == ["Buying Settings-usage_months", "Item-monthly_usage"]


def test_the_usage_settings_are_in_days_and_the_item_shows_a_daily_usage(site):
	module.apply_custom_fields()
	buying = site.create.call_args.args[0][module.BUYING_SETTINGS]
	item = site.create.call_args.args[0][module.ITEM]
	assert {"usage_days", "cover_days", "safety_days"} <= {field["fieldname"] for field in buying}
	assert "daily_usage" in {field["fieldname"] for field in item}
