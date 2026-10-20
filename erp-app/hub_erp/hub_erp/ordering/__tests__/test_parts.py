# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ordering import parts as module
from hub_erp.usage.types.stock_warehouse import StockWarehouse

TODAY = date(2026, 10, 19)
STOCK = StockWarehouse(name="Stock", company="Acme", lft=1, rgt=6)


def part_row(item_code, is_purchase_item=1, end_of_life=None):
	return {
		"item_code": item_code,
		"stock_uom": "Nos",
		"item_min_order_qty": 0,
		"is_purchase_item": is_purchase_item,
		"end_of_life": end_of_life,
		"supplier": "Dyaco",
	}


def reorder_row(item_code):
	return {"item_code": item_code, "warehouse": "Shelf A", "level": 60, "quantity": 60}


@pytest.fixture
def site():
	"""A site where every part has an Item Reorder row of 60 and 60."""
	state = SimpleNamespace(parts=[])
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "getdate", side_effect=lambda value: value),
		mock.patch.object(module, "nowdate", return_value=TODAY),
	):
		frappe.db.sql.side_effect = lambda query, *_args, **_kwargs: (
			state.parts
			if query is module.PARTS_QUERY
			else [reorder_row(row["item_code"]) for row in state.parts]
		)
		frappe.get_all.return_value = []
		state.frappe = frappe
		yield state


def codes(site):
	return [part.item_code for part in module.read_parts("Dyaco", STOCK)]


def test_a_part_that_can_be_bought_is_a_part_of_the_group(site):
	site.parts = [part_row("P1"), part_row("P2", end_of_life=date(2026, 10, 20))]
	assert codes(site) == ["P1", "P2"]


def test_a_retiring_part_is_not_a_part_of_the_group(site):
	# Without this, ERPNext refuses to put it on the Purchase Order and the whole group's drafts roll back.
	site.parts = [part_row("P1"), part_row("P2", is_purchase_item=0)]
	assert codes(site) == ["P1"]


def test_a_part_past_its_end_of_life_is_not_a_part_of_the_group(site):
	site.parts = [part_row("P1"), part_row("P2", end_of_life=date(2026, 10, 19))]
	assert codes(site) == ["P1"]


def test_a_group_of_retiring_parts_has_none_and_reads_no_further(site):
	site.parts = [part_row("P1", is_purchase_item=0)]
	assert codes(site) == []
	site.frappe.get_all.assert_not_called()
