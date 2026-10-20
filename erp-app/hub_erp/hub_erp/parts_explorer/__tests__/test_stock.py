# License: MIT

from unittest import mock

from hub_erp.ordering.types.stock_levels import StockLevels
from hub_erp.parts_explorer import stock as module
from hub_erp.usage.types.stock_warehouse import StockWarehouse


def test_back_order_is_what_the_orders_ask_beyond_the_stock_on_hand():
	# 4 promised to customers and 2 on the shelf: 2 customers wait.
	assert module.back_order(StockLevels(actual=2, reserved=4)) == 2


def test_back_order_is_zero_when_the_stock_fills_the_orders():
	assert module.back_order(StockLevels(actual=13, reserved=4)) == 0


def test_available_is_stock_less_reserved_and_can_be_negative():
	assert StockLevels(actual=13, reserved=4).available == 9
	assert StockLevels(actual=2, reserved=4).available == -2


def test_each_part_gets_its_bin_sums_and_a_part_with_no_bin_gets_none():
	warehouse = StockWarehouse(name="Stores - TC", company="Test Company", lft=2, rgt=3)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.sql.return_value = [
			{"item_code": "BOLT", "actual": 13, "reserved": 4, "ordered": 20, "indented": None}
		]
		levels = module.read_stock_levels(["BOLT", "NUT"], warehouse)
	assert levels == {"BOLT": StockLevels(actual=13, reserved=4, ordered=20, indented=0)}
	assert frappe.db.sql.call_args.args[1] == {"item_codes": ("BOLT", "NUT"), "lft": 2, "rgt": 3}


def test_with_no_warehouse_every_warehouse_is_counted():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.sql.return_value = []
		module.read_stock_levels(["BOLT"], None)
	assert frappe.db.sql.call_args.args[1]["lft"] is None


def test_no_parts_asks_the_database_nothing():
	with mock.patch.object(module, "frappe") as frappe:
		assert module.read_stock_levels([], None) == {}
	frappe.db.sql.assert_not_called()


def test_the_chosen_warehouse_wins_over_the_buying_settings_one():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.return_value = ("Test Company", 2, 3)
		frappe.db.get_single_value.return_value = "All Warehouses - TC"
		assert module.resolve_warehouse("Stores - TC").name == "Stores - TC"
		assert module.resolve_warehouse("").name == "All Warehouses - TC"


def test_no_warehouse_chosen_and_none_in_settings_means_no_warehouse():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_single_value.return_value = None
		assert module.resolve_warehouse("") is None
