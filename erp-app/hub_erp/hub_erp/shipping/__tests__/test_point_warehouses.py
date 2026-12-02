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


def line(point, warehouse="Stores - X", item="BOLT", drop_ship=0, name=None):
	return Row(
		name=name,
		item_code=item,
		warehouse=warehouse,
		fulfillment_point=point,
		delivered_by_supplier=drop_ship,
	)


def sales_order(*lines, docstatus=0, set_warehouse="Stores - X", before=None):
	order = mock.Mock(items=list(lines), docstatus=docstatus, set_warehouse=set_warehouse, company="X")
	order.get.side_effect = lambda field, fallback=None: getattr(order, field, fallback)
	order.get_doc_before_save.return_value = before
	return order


@pytest.fixture
def site():
	"""Points "Counter" and "Dock" have warehouses; "Back room" has none. SERVICE is no stock item."""
	warehouses = {"Counter": "Store - X", "Dock": "Dock - X", "Back room": None, "Ship queue": None}
	# The ERP's own defaults: BOLT's Item Default is "Stores - X"; NUT has none, so Stock Settings' "Main - X" is used.
	item_defaults = {"BOLT": "Stores - X"}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
		mock.patch.object(
			module,
			"get_item_defaults",
			side_effect=lambda item, company: {"default_warehouse": item_defaults.get(item)},
		),
		mock.patch.object(module, "get_item_group_defaults", return_value={}),
		mock.patch.object(module, "get_brand_defaults", return_value={}),
	):
		frappe.db.get_value.side_effect = lambda doctype, name, field, **kwargs: warehouses.get(name)
		frappe.db.get_single_value.side_effect = lambda doctype, field: "Main - X"
		frappe.db.exists.side_effect = lambda doctype, filters: filters["company"] == "X"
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


# The captain's decision: a draft whose Shipping Rule goes from "Store pickup" (point Counter, with the store warehouse)
# to "Ground" (Ship queue, no warehouse) gets back the warehouse the ERP gives a new line.
def test_a_line_that_leaves_the_store_point_for_one_with_no_warehouse_gets_erpnexts_warehouse_back(site):
	before = sales_order(
		line("Counter", "Store - X", name="1"), line("Counter", "Store - X", "NUT", name="2")
	)
	order = sales_order(
		line("Ship queue", "Store - X", name="1"),
		line("Ship queue", "Store - X", "NUT", name="2"),
		set_warehouse="Store - X",
		before=before,
	)
	module.fill_warehouses(order)
	assert [row.warehouse for row in order.items] == ["Stores - X", "Main - X"]
	assert order.set_warehouse == ""


def test_a_warehouse_a_person_changed_stays_when_the_line_leaves_the_store_point(site):
	before = sales_order(line("Counter", "Store - X", name="1"))
	order = sales_order(
		line("Ship queue", "Aisle 4 - X", name="1"), set_warehouse="Aisle 4 - X", before=before
	)
	module.fill_warehouses(order)
	assert order.items[0].warehouse == "Aisle 4 - X"
	assert order.set_warehouse == "Aisle 4 - X"


# The warehouse the ERP gives a new line: the item's default, then its item group's, then its brand's, then Stock Settings'.
@pytest.mark.parametrize(
	("item", "group", "brand", "expected"),
	[
		("Item shelf", "Group shelf", "Brand shelf", "Item shelf"),
		("", "Group shelf", "Brand shelf", "Group shelf"),
		(None, "", "Brand shelf", "Brand shelf"),
		("", "", "", "Main - X"),
	],
)
def test_erpnexts_warehouse_is_the_item_then_group_then_brand_then_stock_settings_default(
	item, group, brand, expected
):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_item_defaults", return_value={"default_warehouse": item}),
		mock.patch.object(module, "get_item_group_defaults", return_value={"default_warehouse": group}),
		mock.patch.object(module, "get_brand_defaults", return_value={"default_warehouse": brand}),
	):
		frappe.db.get_single_value.return_value = "Main - X"
		frappe.db.exists.side_effect = lambda doctype, filters: (
			filters == {"name": "Main - X", "company": "X"}
		)

		assert module.erpnext_warehouse("BOLT", "X") == expected


# The ERP's get_item_warehouse uses Stock Settings' warehouse only when it is of the line's company.
def test_a_line_that_leaves_the_store_point_keeps_the_store_warehouse_when_stock_settings_is_of_another_company(
	site,
):
	before = sales_order(line("Counter", "Store - X", "NUT", name="1"))
	order = sales_order(
		line("Ship queue", "Store - X", "NUT", name="1"), set_warehouse="Store - X", before=before
	)
	order.company = "Y"
	module.fill_warehouses(order)
	assert order.items[0].warehouse == "Store - X"
