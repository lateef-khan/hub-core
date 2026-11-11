# License: MIT
"""A point's warehouse fills the draft order's `set_warehouse` and its stock lines' warehouses (the fulfillment model
design, section 3.2, piece P12), per line as the captain chose: each stock line takes the warehouse of its own point."""

from unittest import mock

import pytest

from hub_erp.shipping import point_warehouses as module


class Row(dict):
	__getattr__ = dict.get

	def __setattr__(self, key, value):
		self[key] = value


def line(point, warehouse="Stores - X", item="BOLT", drop_ship=0):
	return Row(item_code=item, warehouse=warehouse, fulfillment_point=point, delivered_by_supplier=drop_ship)


def sales_order(*lines, docstatus=0, set_warehouse="Stores - X"):
	order = mock.Mock(items=list(lines), docstatus=docstatus, set_warehouse=set_warehouse)
	order.get.side_effect = lambda field, fallback=None: order.items if field == "items" else fallback
	return order


@pytest.fixture
def site():
	"""Points "Counter" and "Dock" have warehouses; "Back room" has none. SERVICE is no stock item."""
	warehouses = {"Counter": "Store - X", "Dock": "Dock - X", "Back room": None}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
	):
		frappe.db.get_value.side_effect = lambda doctype, name, field, **kwargs: warehouses.get(name)
		yield


def test_a_stock_line_takes_the_warehouse_of_its_point_and_so_does_the_order(site):
	order = sales_order(line("Counter"), line("Counter", item="NUT"))
	module.fill_warehouses(order)
	assert [row.warehouse for row in order.items] == ["Store - X", "Store - X"]
	assert order.set_warehouse == "Store - X"


def test_lines_on_two_points_take_their_own_warehouses_and_the_orders_stays(site):
	order = sales_order(line("Counter"), line("Dock", item="NUT"), set_warehouse="Stores - X")
	module.fill_warehouses(order)
	assert [row.warehouse for row in order.items] == ["Store - X", "Dock - X"]
	assert order.set_warehouse == "Stores - X"


def test_a_service_line_and_a_drop_ship_line_keep_what_they_have(site):
	order = sales_order(
		line("Counter"),
		line("Counter", warehouse=None, item="SERVICE"),
		line("Counter", warehouse=None, item="NUT", drop_ship=1),
	)
	module.fill_warehouses(order)
	assert [row.warehouse for row in order.items] == ["Store - X", None, None]
	assert order.set_warehouse == "Store - X"


def test_a_point_with_no_warehouse_changes_nothing(site):
	order = sales_order(line("Back room", warehouse="Aisle 4 - X"), set_warehouse="Aisle 4 - X")
	module.fill_warehouses(order)
	assert order.items[0].warehouse == "Aisle 4 - X"
	assert order.set_warehouse == "Aisle 4 - X"


def test_a_line_with_no_point_keeps_its_warehouse_and_the_order_stays(site):
	order = sales_order(line("Counter"), line("", warehouse="Aisle 4 - X", item="NUT"))
	module.fill_warehouses(order)
	assert [row.warehouse for row in order.items] == ["Store - X", "Aisle 4 - X"]
	assert order.set_warehouse == "Stores - X"


def test_a_submitted_order_keeps_its_warehouses(site):
	order = sales_order(line("Counter", warehouse="Aisle 4 - X"), docstatus=1, set_warehouse="Aisle 4 - X")
	module.fill_warehouses(order)
	assert order.items[0].warehouse == "Aisle 4 - X"
	assert order.set_warehouse == "Aisle 4 - X"
