# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.parts_explorer import columns as module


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
		field("rate", "Currency"),
		field("note", "Small Text"),
	)
	assert [(f["fieldname"], f["fieldtype"]) for f in found] == [
		("dyaco_no", "Data"),
		("rate", "Currency"),
		("note", "Data"),
	]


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


def test_the_columns_run_item_name_the_list_view_fields_then_the_numbers_and_end_with_actions():
	fields = [
		{"fieldname": "dyaco_no", "label": "Dyaco No.", "fieldtype": "Data", "options": None},
		{"fieldname": "rate", "label": "Rate", "fieldtype": "Currency", "options": None},
	]
	names = [c["fieldname"] for c in module.report_columns(fields)]
	assert names == [
		"item_code",
		"item_name",
		"dyaco_no",
		"qty",
		"status",
		"item_group",
		"uom",
		"brand",
		"stock",
		"reserved",
		"back_order",
		"available",
		"on_order",
		"alternatives",
		"attachments",
		"bom",
		"rate",
		"actions",
	]


def test_a_list_view_field_named_like_one_of_the_grids_own_columns_does_not_repeat_it():
	fields = [{"fieldname": "stock", "label": "Stock", "fieldtype": "Float", "options": None}]
	names = [c["fieldname"] for c in module.report_columns(fields)]
	assert names.count("stock") == 1


def test_a_compare_puts_the_change_column_first_and_a_plain_grid_has_none():
	names = [c["fieldname"] for c in module.report_columns([])]
	assert "change" not in names
	compare = [c["fieldname"] for c in module.report_columns([], compare=True)]
	assert compare == ["change", *names]
