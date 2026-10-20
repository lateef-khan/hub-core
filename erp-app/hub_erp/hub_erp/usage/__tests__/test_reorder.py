# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usage import reorder as module
from hub_erp.usage.types.item_usage import ItemUsage
from hub_erp.usage.types.stock_warehouse import StockWarehouse

STOCK = StockWarehouse(name="Stock Room", company="Acme", lft=1, rgt=6)
# The worked example: 60 over 6 months is 10 a month, so a level and a quantity of 60.
USAGE = ItemUsage(monthly_usage=10, reorder_level=60, reorder_qty=60, usage_from=None)
NO_USAGE = ItemUsage(monthly_usage=0, reorder_level=0, reorder_qty=0, usage_from=None)


def row(name, parent, warehouse="Shelf A", group="Stock Room", kind="Purchase", level=0, qty=0, idx=1):
	return SimpleNamespace(
		name=name,
		parent=parent,
		idx=idx,
		warehouse_group=group,
		warehouse=warehouse,
		material_request_type=kind,
		warehouse_reorder_level=level,
		warehouse_reorder_qty=qty,
		get=lambda field, default=None: {
			"warehouse_reorder_level": level,
			"warehouse_reorder_qty": qty,
			"warehouse_group": group,
			"warehouse": warehouse,
		}.get(field, default),
	)


@pytest.fixture
def site():
	"""A site where Shelf A and Shelf B are the shelves in the stock warehouse, Old Shelf is a disabled one in
	it, and Stock Settings names Shelf B."""
	state = SimpleNamespace(rows=[], item_defaults=[], shelves=["Shelf A", "Shelf B"])

	def get_all(doctype, **kwargs):
		if doctype == "Warehouse":
			return [
				*(SimpleNamespace(name=name, is_group=0, disabled=0) for name in state.shelves),
				SimpleNamespace(name="Stock Room", is_group=1, disabled=0),
				SimpleNamespace(name="Old Shelf", is_group=0, disabled=1),
			]
		if doctype == "Item Default":
			return [SimpleNamespace(parent=p, default_warehouse=w) for p, w in state.item_defaults]
		return state.rows

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_all.side_effect = get_all
		frappe.db.get_single_value.return_value = "Shelf B"
		state.frappe = frappe
		yield state


def inserted(site):
	return [call.args[0] for call in site.frappe.get_doc.call_args_list]


def updated(site):
	return {call.args[1]: call.args[2] for call in site.frappe.db.set_value.call_args_list}


def test_an_item_with_no_row_gets_one_with_its_level_and_quantity_on_its_default_shelf(site):
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert inserted(site) == [
		{
			"doctype": "Item Reorder",
			"parent": "P1",
			"parenttype": "Item",
			"parentfield": "reorder_levels",
			"idx": 1,
			"material_request_type": "Purchase",
			"warehouse_group": "Stock Room",
			"warehouse": "Shelf A",
			"warehouse_reorder_level": 60,
			"warehouse_reorder_qty": 60,
		}
	]
	site.frappe.get_doc.return_value.db_insert.assert_called_once()


def test_an_item_with_no_default_shelf_gets_the_one_in_stock_settings(site):
	module.sync_reorder_rows(STOCK, {"P1": USAGE})
	assert inserted(site)[0]["warehouse"] == "Shelf B"


def test_an_item_with_no_usage_still_gets_a_row_of_zero_and_zero(site):
	module.sync_reorder_rows(STOCK, {"P1": NO_USAGE})
	assert (inserted(site)[0]["warehouse_reorder_level"], inserted(site)[0]["warehouse_reorder_qty"]) == (
		0,
		0,
	)


def test_a_default_shelf_outside_the_stock_warehouse_is_not_used(site):
	site.item_defaults = [("P1", "Far Shelf")]
	module.sync_reorder_rows(STOCK, {"P1": USAGE})
	assert inserted(site)[0]["warehouse"] == "Shelf B"


def test_an_item_with_no_shelf_inside_the_stock_warehouse_gets_no_row(site):
	site.shelves = []
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == set()
	site.frappe.get_doc.assert_not_called()


def numbers(group="Stock Room", warehouse="Shelf A", level=60, qty=60):
	return {
		"warehouse_group": group,
		"warehouse": warehouse,
		"warehouse_reorder_level": level,
		"warehouse_reorder_qty": qty,
	}


def deleted(site):
	return [call.args[1]["name"] for call in site.frappe.db.delete.call_args_list]


def test_the_purchase_row_is_updated_in_place_when_its_values_change(site):
	site.rows = [row("R1", "P1", level=10, qty=10)]
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert updated(site) == {"R1": numbers()}
	assert site.frappe.db.set_value.call_args.kwargs == {"update_modified": False}
	site.frappe.get_doc.assert_not_called()


def test_when_the_item_moves_to_another_shelf_the_same_row_moves_with_it(site):
	site.rows = [row("R1", "P1", warehouse="Shelf A", level=60, qty=60)]
	site.item_defaults = [("P1", "Shelf B")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert updated(site) == {"R1": numbers(warehouse="Shelf B")}
	site.frappe.get_doc.assert_not_called()


def test_when_stock_settings_names_another_shelf_the_row_of_an_item_with_no_default_moves_with_it(site):
	site.rows = [row("R1", "P1", warehouse="Shelf A", level=60, qty=60)]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert updated(site) == {"R1": numbers(warehouse="Shelf B")}
	site.frappe.get_doc.assert_not_called()


def test_a_row_on_a_disabled_shelf_inside_the_stock_warehouse_is_moved_too(site):
	site.rows = [row("R1", "P1", warehouse="Old Shelf", level=60, qty=60)]
	site.item_defaults = [("P1", "Shelf A")]
	module.sync_reorder_rows(STOCK, {"P1": USAGE})
	assert updated(site) == {"R1": numbers()}
	site.frappe.get_doc.assert_not_called()


def test_when_the_stock_warehouse_becomes_its_parent_group_the_row_moves_to_it_in_place(site):
	site.rows = [row("R1", "P1", group="Stock Room", level=60, qty=60)]
	site.item_defaults = [("P1", "Shelf A")]
	parent = StockWarehouse(name="All Warehouses", company="Acme", lft=0, rgt=9)
	assert module.sync_reorder_rows(parent, {"P1": USAGE}) == {"P1"}
	assert updated(site) == {"R1": numbers(group="All Warehouses")}
	site.frappe.get_doc.assert_not_called()


def test_a_duplicated_item_gets_its_own_numbers_in_the_row_it_copied(site):
	site.rows = [row("R1", "P2", level=60, qty=60)]
	site.item_defaults = [("P2", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P2": NO_USAGE}) == {"P2"}
	assert updated(site) == {"R1": numbers(level=0, qty=0)}
	site.frappe.get_doc.assert_not_called()


def test_of_two_purchase_rows_in_the_stock_warehouse_the_lower_idx_one_is_kept_and_the_other_deleted(site):
	site.rows = [
		row("R1", "P1", warehouse="Shelf A", level=60, qty=60, idx=1),
		row("R2", "P1", warehouse="Shelf B", level=5, qty=5, idx=2),
	]
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert deleted(site) == ["R2"]
	assert updated(site) == {}
	site.frappe.get_doc.assert_not_called()


def test_a_second_run_writes_nothing(site):
	site.rows = [row("R1", "P1", level=60, qty=60)]
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == set()
	site.frappe.db.set_value.assert_not_called()
	site.frappe.db.delete.assert_not_called()
	site.frappe.get_doc.assert_not_called()


def test_rows_of_another_request_type_or_for_a_warehouse_outside_are_never_touched(site):
	site.rows = [
		row("U1", "P1", warehouse="Far Shelf", group="Far Room", level=5, qty=5, idx=1),
		row("U2", "P1", warehouse="Shelf A", kind="Material Issue", level=7, qty=7, idx=2),
		row("U3", "P1", warehouse="Shelf A", kind="Transfer", level=8, qty=8, idx=3),
	]
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == {"P1"}
	assert updated(site) == {}
	site.frappe.db.delete.assert_not_called()
	assert [(doc["idx"], doc["warehouse"], doc["material_request_type"]) for doc in inserted(site)] == [
		(4, "Shelf A", "Purchase")
	]


def test_an_item_with_no_shelf_keeps_its_rows(site):
	site.shelves = []
	site.rows = [row("R1", "P1", level=10, qty=10)]
	assert module.sync_reorder_rows(STOCK, {"P1": USAGE}) == set()
	site.frappe.db.set_value.assert_not_called()
	site.frappe.db.delete.assert_not_called()


def test_the_purchase_rows_of_a_retiring_item_in_the_stock_warehouse_are_deleted(site):
	site.rows = [
		row("R1", "P1", warehouse="Shelf A", level=60, qty=60, idx=1),
		row("R2", "P1", warehouse="Shelf B", level=5, qty=5, idx=2),
	]
	assert module.sync_reorder_rows(STOCK, {}, {"P1"}) == {"P1"}
	assert deleted(site) == ["R1", "R2"]
	site.frappe.get_doc.assert_not_called()
	site.frappe.db.set_value.assert_not_called()


def test_a_retiring_item_keeps_the_rows_that_are_not_the_jobs(site):
	site.rows = [
		row("U1", "P1", warehouse="Far Shelf", group="Far Room", level=5, qty=5, idx=1),
		row("U2", "P1", warehouse="Shelf A", kind="Material Issue", level=7, qty=7, idx=2),
	]
	assert module.sync_reorder_rows(STOCK, {}, {"P1"}) == set()
	site.frappe.db.delete.assert_not_called()


def test_a_retiring_item_with_no_row_gets_none_and_counts_as_unwritten(site):
	site.item_defaults = [("P1", "Shelf A")]
	assert module.sync_reorder_rows(STOCK, {}, {"P1"}) == set()
	site.frappe.get_doc.assert_not_called()
