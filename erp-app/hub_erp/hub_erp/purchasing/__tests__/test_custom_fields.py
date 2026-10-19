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


def test_item_reorder_gets_a_read_only_check_for_the_row_the_usage_job_keeps(site):
	module.apply_custom_fields()
	fields = site.create.call_args.args[0][module.ITEM_REORDER]
	assert [(f["fieldname"], f["fieldtype"], f["label"]) for f in fields] == [
		("hub_erp_managed", "Check", "Set by usage job")
	]
	assert (fields[0]["read_only"], fields[0].get("no_copy", 0), fields[0].get("hidden", 0)) == (1, 0, 0)
