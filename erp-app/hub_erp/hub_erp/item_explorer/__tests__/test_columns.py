# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.item_explorer import columns as module
from hub_erp.item_explorer.prices import PriceColumn


@pytest.fixture(autouse=True)
def translate():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


def field(fieldname, fieldtype="Data", in_list_view=1, hidden=0, permlevel=0, label=None, options=None):
	return SimpleNamespace(
		fieldname=fieldname,
		fieldtype=fieldtype,
		in_list_view=in_list_view,
		hidden=hidden,
		permlevel=permlevel,
		label=label or fieldname.title(),
		options=options,
	)


def with_fields(*fields, readable=(0,)):
	with mock.patch.object(module, "frappe") as frappe:
		meta = frappe.get_meta.return_value
		meta.fields = list(fields)
		meta.get_permlevel_access.return_value = list(readable)
		return module.line_fields()


def test_a_list_view_field_of_bom_item_gets_a_column_and_the_ones_the_grid_shows_already_do_not():
	found = with_fields(
		field("item_code", "Link"),
		field("qty", "Float"),
		field("uom", "Link"),
		field("dyaco_no", "Data", label="Dyaco No."),
		field("note", "Small Text"),
		field("weight", "Float"),
	)
	assert [(f["fieldname"], f["fieldtype"]) for f in found] == [
		("dyaco_no", "Data"),
		("note", "Data"),
		("weight", "Float"),
	]


def test_rate_and_amount_of_the_bom_line_get_no_column_but_another_money_field_does():
	found = with_fields(field("rate", "Currency"), field("amount", "Currency"), field("freight", "Currency"))
	assert [f["fieldname"] for f in found] == ["freight"]


def test_a_field_that_is_not_in_the_list_view_hidden_unreadable_or_of_a_layout_type_gets_no_column():
	found = with_fields(
		field("shown"),
		field("not_listed", in_list_view=0),
		field("hidden_one", hidden=1),
		field("secret", permlevel=1),
		field("break", "Section Break"),
	)
	assert [f["fieldname"] for f in found] == ["shown"]


def test_a_field_of_a_higher_permission_level_shows_to_a_user_who_may_read_that_level():
	found = with_fields(field("secret", permlevel=1), readable=(0, 1))
	assert [f["fieldname"] for f in found] == ["secret"]


def test_a_link_column_keeps_its_options():
	found = with_fields(field("supplier", "Link", options="Supplier"))
	assert found[0]["options"] == "Supplier"


def test_the_columns_run_item_name_the_list_view_fields_then_the_numbers():
	fields = [
		{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": None},
		{"fieldname": "freight", "label": "Freight", "fieldtype": "Currency", "options": None},
	]
	names = [c["fieldname"] for c in module.grid_columns(fields, prices=[])]
	assert names == [
		"item_code",
		"item_name",
		"dyaco_no",
		"qty",
		"item_group",
		"uom",
		"brand",
		"stock",
		"reserved",
		"back_order",
		"available",
		"on_order",
		"attachments",
		"freight",
	]


def test_status_alternatives_and_bom_have_no_column():
	names = [c["fieldname"] for c in module.grid_columns([], prices=[])]
	assert not {"status", "alternatives", "bom"} & set(names)


def test_the_money_columns_come_right_after_qty_with_their_currency():
	prices = [
		PriceColumn(id="price_a", label="Dealer", source="Price List", price_list="Dealer", currency="USD"),
		PriceColumn(id="price_b", label="Cost", source="Valuation Rate"),
	]
	found = module.grid_columns(
		[{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": None}], prices=prices
	)
	names = [c["fieldname"] for c in found]
	assert names[names.index("qty") :][:4] == ["qty", "price_a", "price_b", "item_group"]
	dealer, cost = (c for c in found if c["fieldname"] in ("price_a", "price_b"))
	assert (dealer["label"], dealer["fieldtype"], dealer["currency"]) == ("Dealer", "Currency", "USD")
	assert (cost["label"], cost["fieldtype"], "currency" in cost) == ("Cost", "Currency", False)


def test_attachments_is_a_column_of_its_own_type():
	column = next(c for c in module.grid_columns([], prices=[]) if c["fieldname"] == "attachments")
	assert column["fieldtype"] == "Attachments"


def test_item_item_name_and_the_text_fields_of_bom_item_have_a_filter_box_and_no_other_column_does():
	fields = [
		{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": None},
		{"fieldname": "supplier", "label": "Supplier", "fieldtype": "Link", "options": "Supplier"},
		{"fieldname": "weight", "label": "Weight", "fieldtype": "Float", "options": None},
	]
	found = module.grid_columns(fields, compare=True, prices=[])
	assert [c["fieldname"] for c in found if c.get("filterable")] == ["item_code", "item_name", "dyaco_no"]


def test_the_fields_with_a_filter_box_are_item_item_name_and_the_text_fields_of_bom_item():
	fields = [
		{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": None},
		{"fieldname": "weight", "label": "Weight", "fieldtype": "Float", "options": None},
	]
	assert module.filterable_fields(fields) == ["item_code", "item_name", "dyaco_no"]


def test_a_list_view_field_named_like_one_of_the_grids_own_columns_does_not_repeat_it():
	fields = [{"fieldname": "stock", "label": "Stock", "fieldtype": "Float", "options": None}]
	names = [c["fieldname"] for c in module.grid_columns(fields, prices=[])]
	assert names.count("stock") == 1


def test_a_compare_puts_the_change_column_first_and_a_plain_grid_has_none():
	names = [c["fieldname"] for c in module.grid_columns([], prices=[])]
	assert "change" not in names
	compare = [c["fieldname"] for c in module.grid_columns([], compare=True, prices=[])]
	assert compare == ["change", *names]
