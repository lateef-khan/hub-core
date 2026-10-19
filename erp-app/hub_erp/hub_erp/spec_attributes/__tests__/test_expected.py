# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.spec_attributes import expected as module


def group_row(parent, attribute, idx):
	return {"parent": parent, "attribute": attribute, "idx": idx}


@pytest.fixture
def groups():
	"""Item Groups Parts > Motors, Motors expecting Power then Voltage and Parts expecting Voltage then Color."""
	rows = [
		group_row("Motors", "Voltage", 2),
		group_row("Motors", "Power", 1),
		group_row("Parts", "Color", 2),
		group_row("Parts", "Voltage", 1),
	]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.return_value = (3, 4)
		frappe.get_all.side_effect = lambda doctype, **kwargs: (
			["Motors", "Parts"] if doctype == "Item Group" else rows
		)
		yield frappe


def item(group, *rows):
	"""An Item as the validate hook sees it: `get` reads a field, `append` adds a child row. A row is a dict."""
	fields = {"item_group": group, "spec_attributes": list(rows)}
	return SimpleNamespace(
		get=fields.get,
		append=lambda table, row: fields[table].append({"attribute_value": None, **row}),
		rows=lambda: [(row["attribute"], row["attribute_value"]) for row in fields["spec_attributes"]],
	)


def test_the_group_comes_first_then_its_parent_and_an_attribute_listed_twice_counts_once(groups):
	assert module.expected_attributes("Motors") == ["Power", "Voltage", "Color"]


def test_an_item_without_a_group_expects_nothing(groups):
	assert module.expected_attributes(None) == []


def test_each_missing_expected_attribute_gets_an_empty_row_and_a_users_own_rows_stay(groups):
	doc = item(
		"Motors",
		{"attribute": "Power", "attribute_value": "2HP"},
		{"attribute": "Material", "attribute_value": "Steel"},
	)
	module.add_expected_rows(doc)
	assert doc.rows() == [("Power", "2HP"), ("Material", "Steel"), ("Voltage", None), ("Color", None)]


def test_saving_again_adds_nothing(groups):
	doc = item("Motors")
	module.add_expected_rows(doc)
	first = doc.rows()
	module.add_expected_rows(doc)
	assert doc.rows() == first == [("Power", None), ("Voltage", None), ("Color", None)]
