# License: MIT

import sys
import types
from unittest import mock

import pytest

from hub_erp.shop import group_stock as module

GROUP = "Spirit Warehouse - SM"
LEAF = "Stores - SM"


class Dict(dict):
	__getattr__ = dict.get


@pytest.fixture
def webshop():
	"""Webshop's stock modules with stand-ins that keep their calls, and a site where GROUP is a group warehouse and
	LEAF is not. Part P-1's Website Item is in GROUP, part P-2's in LEAF."""
	calls = types.SimpleNamespace(qty=[], availability=[], adjusted=[])

	def get_web_item_qty_in_stock(item_code, item_warehouse_field, warehouse=None):
		calls.qty.append((item_code, item_warehouse_field, warehouse))
		return "webshop's answer"

	def get_stock_availability(item_code, warehouse):
		calls.availability.append((item_code, warehouse))
		return "webshop's answer"

	def adjust_qty_for_expired_items(item_code, stock_qty, warehouse):
		calls.adjusted.append((item_code, stock_qty, warehouse))
		return stock_qty[0][0] - 1

	product = types.ModuleType("webshop.webshop.utils.product")
	product.get_web_item_qty_in_stock = get_web_item_qty_in_stock
	product.adjust_qty_for_expired_items = adjust_qty_for_expired_items
	product_info = types.ModuleType("webshop.webshop.shopping_cart.product_info")
	product_info.get_web_item_qty_in_stock = get_web_item_qty_in_stock
	cart = types.ModuleType("webshop.webshop.shopping_cart.cart")
	cart.get_web_item_qty_in_stock = get_web_item_qty_in_stock
	wishlist = types.ModuleType("webshop.templates.pages.wishlist")
	wishlist.get_stock_availability = get_stock_availability
	modules = {
		"webshop.webshop.utils.product": product,
		"webshop.webshop.shopping_cart.product_info": product_info,
		"webshop.webshop.shopping_cart.cart": cart,
		"webshop.templates.pages.wishlist": wishlist,
	}

	def cached_value(doctype, name, field):
		assert doctype == "Warehouse"
		if field == "is_group":
			return 1 if name == GROUP else 0
		return [10, 4089]

	def get_value(doctype, filters, field):
		if doctype == "Item":
			return (None, 1)
		return {"P-1": GROUP, "P-2": LEAF}.get(filters["item_code"])

	with (
		mock.patch.dict(sys.modules, modules),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "flt", lambda value: float(value or 0)),
		mock.patch.object(module, "_has_expired_batches", return_value=False) as expired,
	):
		frappe._dict = Dict
		frappe.get_cached_value.side_effect = cached_value
		frappe.db.get_value.side_effect = get_value
		frappe.db.sql.return_value = []
		module.install()
		yield types.SimpleNamespace(
			calls=calls,
			frappe=frappe,
			expired=expired,
			qty=product_info.get_web_item_qty_in_stock,
			availability=wishlist.get_stock_availability,
			modules=modules,
		)


def queries(frappe) -> int:
	return frappe.db.sql.call_count + frappe.db.get_value.call_count + frappe.get_all.call_count


def test_a_part_in_a_group_warehouse_reads_the_stock_of_every_warehouse_under_it_in_one_query(webshop):
	"""Webshop runs one query for each warehouse under the group: 2,039 of them on Spirit's shop."""
	webshop.frappe.db.sql.return_value = [("6-3-A - SM", 3.0), ("14-2-B - SM", 2.0)]

	answer = webshop.qty("P-1", "website_warehouse")

	assert answer == {"in_stock": 1, "stock_qty": 5.0, "is_stock_item": 1}
	assert webshop.frappe.db.sql.call_count == 1
	assert webshop.frappe.db.sql.call_args.args[1] == {"item_code": "P-1", "lft": 10, "rgt": 4089}
	# The Item and the Website Item, then the Bins.
	assert queries(webshop.frappe) == 3
	assert webshop.calls.qty == []


def test_a_warehouse_counts_its_first_row_only_as_webshop_does(webshop):
	"""Two conversion rows for the sales UOM give a Bin two rows; Webshop takes the first."""
	webshop.frappe.db.sql.return_value = [("6-3-A - SM", 3.0), ("6-3-A - SM", 7.0), ("14-2-B - SM", 2.0)]

	assert webshop.qty("P-1", "website_warehouse")["stock_qty"] == 5.0


def test_a_part_with_no_bin_under_the_group_is_out_of_stock(webshop):
	assert webshop.qty("P-1", "website_warehouse") == {"in_stock": 0, "stock_qty": 0.0, "is_stock_item": 1}
	webshop.expired.assert_not_called()


def test_expired_batches_are_taken_off_each_warehouse_by_webshops_own_step(webshop):
	webshop.expired.return_value = True
	webshop.frappe.db.sql.return_value = [("6-3-A - SM", 3.0), ("14-2-B - SM", 2.0)]

	assert webshop.qty("P-1", "website_warehouse")["stock_qty"] == 3.0
	assert webshop.calls.adjusted == [
		("P-1", [(3.0,)], "6-3-A - SM"),
		("P-1", [(2.0,)], "14-2-B - SM"),
	]


def test_a_warehouse_that_is_not_a_group_goes_to_webshop(webshop):
	assert webshop.qty("P-2", "website_warehouse") == "webshop's answer"
	assert webshop.calls.qty == [("P-2", "website_warehouse", LEAF)]
	webshop.frappe.db.sql.assert_not_called()


def test_a_warehouse_given_by_the_caller_is_used(webshop):
	"""A product bundle's part is read in the bundle's warehouse (utils/product.py, `get_non_stock_item_status`)."""
	webshop.qty("P-2", "website_warehouse", GROUP)
	assert webshop.frappe.db.sql.call_args.args[1]["item_code"] == "P-2"
	assert webshop.calls.qty == []


@pytest.mark.parametrize(("total", "available"), [(4.0, True), (0, False), (None, False)])
def test_the_in_stock_mark_of_a_group_warehouse_is_one_query(webshop, total, available):
	webshop.frappe.db.sql.return_value = [(total,)]

	assert webshop.availability("P-1", GROUP) is available
	assert webshop.frappe.db.sql.call_count == 1
	assert queries(webshop.frappe) == 1


def test_the_in_stock_mark_of_another_warehouse_goes_to_webshop(webshop):
	assert webshop.availability("P-2", LEAF) == "webshop's answer"
	assert webshop.availability("P-3", None) == "webshop's answer"
	assert webshop.calls.availability == [("P-2", LEAF), ("P-3", None)]


def test_every_module_that_calls_the_stock_step_gets_the_same_wrapped_one(webshop):
	holders = [webshop.modules[name] for name in module.QTY_MODULES]
	assert len({id(holder.get_web_item_qty_in_stock) for holder in holders}) == 1


def test_installing_twice_wraps_once(webshop):
	module.install()
	assert (
		webshop.modules["webshop.webshop.shopping_cart.product_info"].get_web_item_qty_in_stock is webshop.qty
	)
	assert webshop.modules["webshop.templates.pages.wishlist"].get_stock_availability is webshop.availability


def test_install_does_nothing_on_a_bench_without_webshop():
	with mock.patch.dict(sys.modules, {"webshop": None}):
		module.install()
