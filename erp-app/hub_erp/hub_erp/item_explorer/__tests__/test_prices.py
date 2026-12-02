# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.item_explorer import prices as module
from hub_erp.item_explorer import stock
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.usage.types.stock_warehouse import StockWarehouse

TODAY = date(2026, 10, 22)


def part(name, stock_uom="Nos"):
	return ItemInfo(
		name=name,
		item_name=name,
		item_group="",
		stock_uom=stock_uom,
		brand="",
		disabled=False,
		image="",
	)


def setting(name, label, source, price_list="", roles=""):
	return SimpleNamespace(name=name, label=label, source=source, price_list=price_list, roles=roles)


@pytest.fixture
def site():
	"""What the money columns read from the ERP, made up. `site.rows` are the settings rows."""
	site = SimpleNamespace(rows=[], readable={"Item Price", "Bin"}, roles=["Stock User", "All"])
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(stock, "frappe") as stock_frappe:
		frappe.get_cached_doc.return_value.get.side_effect = lambda field: site.rows
		frappe.has_permission.side_effect = lambda doctype, ptype: (
			ptype == "read" and doctype in site.readable
		)
		frappe.get_roles.side_effect = lambda: site.roles
		frappe.get_cached_value.return_value = "USD"
		site.frappe = frappe
		site.bins = stock_frappe.db.sql
		yield site


def test_a_column_is_a_row_of_the_settings_with_the_currency_of_its_price_list(site):
	site.rows = [setting("a1", "Dealer", "Price List", "Dealer"), setting("b2", "Cost", "Valuation Rate")]
	found = module.readable_columns()
	assert [(c.id, c.label, c.source, c.price_list, c.currency) for c in found] == [
		("price_a1", "Dealer", "Price List", "Dealer", "USD"),
		("price_b2", "Cost", "Valuation Rate", "", ""),
	]


def test_a_user_who_may_not_read_item_prices_gets_no_price_list_column_but_keeps_the_valuation_rate(site):
	site.rows = [setting("a1", "Dealer", "Price List", "Dealer"), setting("b2", "Cost", "Valuation Rate")]
	site.readable = {"Bin"}
	assert [c.label for c in module.readable_columns()] == ["Cost"]


def test_a_user_who_may_not_read_bins_gets_no_valuation_rate_column(site):
	site.rows = [setting("a1", "Dealer", "Price List", "Dealer"), setting("b2", "Cost", "Valuation Rate")]
	site.readable = {"Item Price"}
	assert [c.label for c in module.readable_columns()] == ["Dealer"]


SPIRIT_ROWS = [
	setting("c1", "Cost", "Price List", "Standard Buying", roles="Purchase Manager\nStock Manager"),
	setting("d2", "Dealer", "Price List", "Dealer"),
]


def test_a_column_with_roles_is_shown_to_a_user_with_one_of_them_without_item_price_read(site):
	site.rows = SPIRIT_ROWS
	site.readable = set()
	site.roles = ["Stock Manager", "All"]
	found = module.readable_columns()
	assert [(c.label, c.by_role) for c in found] == [("Cost", True)]


def test_a_column_with_roles_is_hidden_from_a_user_without_them_even_with_item_price_read(site):
	site.rows = SPIRIT_ROWS
	site.roles = ["Stock User", "All"]
	assert [c.label for c in module.readable_columns()] == ["Dealer"]


def test_a_role_line_is_trimmed_and_a_blank_line_is_no_role(site):
	site.rows = [setting("c1", "Cost", "Valuation Rate", roles="  Stock Manager  \n\n")]
	site.roles = ["Stock Manager"]
	assert [c.label for c in module.readable_columns()] == ["Cost"]
	site.rows = [setting("c1", "Cost", "Valuation Rate", roles=" \n ")]
	site.roles = []
	assert [c.label for c in module.readable_columns()] == ["Cost"]


def test_a_row_with_no_price_list_is_no_column(site):
	site.rows = [setting("a1", "Dealer", "Price List", "")]
	assert module.readable_columns() == []


def test_a_site_with_no_money_columns_reads_no_prices(site):
	assert module.readable_columns() == []
	assert module.read_prices([], {"BOLT": part("BOLT")}, TODAY, None) == {}


def price(code, rate, **values):
	return {
		"item_code": code,
		"price_list_rate": rate,
		"uom": None,
		"valid_from": None,
		"valid_upto": None,
		**values,
	}


DEALER = module.PriceColumn(id="price_a1", label="Dealer", source="Price List", price_list="Dealer")


def test_a_price_is_read_for_each_part_in_one_query_for_the_price_list_for_everyone(site):
	site.frappe.get_list.return_value = [price("BOLT", 2.5), price("NUT", 0.4)]
	found = module.read_prices(
		[DEALER], {"BOLT": part("BOLT"), "NUT": part("NUT"), "WASHER": part("WASHER")}, TODAY, None
	)
	assert found == {"price_a1": {"BOLT": 2.5, "NUT": 0.4}}
	site.frappe.get_list.assert_called_once()
	filters = site.frappe.get_list.call_args.kwargs["filters"]
	assert filters["price_list"] == "Dealer"
	assert filters["item_code"] == ["in", ["BOLT", "NUT", "WASHER"]]
	assert [filters[f] for f in ("customer", "supplier", "batch_no")] == [["is", "not set"]] * 3


def test_a_price_in_another_uom_or_outside_its_dates_is_not_used(site):
	site.frappe.get_list.return_value = [
		price("BOLT", 99, uom="Box"),
		price("NUT", 99, valid_from=date(2026, 10, 23)),
		price("WASHER", 99, valid_upto=date(2026, 10, 21)),
		price("SCREW", 1, uom="Nos", valid_from=TODAY, valid_upto=TODAY),
	]
	parts = {code: part(code) for code in ("BOLT", "NUT", "WASHER", "SCREW")}
	assert module.read_prices([DEALER], parts, TODAY, None) == {"price_a1": {"SCREW": 1.0}}


def test_when_two_prices_are_valid_the_one_that_began_last_wins(site):
	site.frappe.get_list.return_value = [
		price("BOLT", 1, valid_from=date(2026, 1, 1)),
		price("BOLT", 3, valid_from=date(2026, 9, 1)),
		price("BOLT", 2, valid_from=date(2026, 5, 1)),
		price("NUT", 5),
		price("NUT", 6, valid_from=date(2026, 1, 1)),
	]
	found = module.read_prices([DEALER], {"BOLT": part("BOLT"), "NUT": part("NUT")}, TODAY, None)
	assert found == {"price_a1": {"BOLT": 3.0, "NUT": 6.0}}


def test_a_column_with_roles_reads_its_prices_without_the_users_item_price_permission(site):
	# The role decides who sees the column, so the read must not hang on Item Price read.
	cost = module.PriceColumn(
		id="price_c1", label="Cost", source="Price List", price_list="Standard Buying", by_role=True
	)
	site.frappe.get_all.return_value = [price("BOLT", 0.6)]
	assert module.read_prices([cost], {"BOLT": part("BOLT")}, TODAY, None) == {"price_c1": {"BOLT": 0.6}}
	assert site.frappe.get_all.call_args.kwargs["filters"]["price_list"] == "Standard Buying"
	site.frappe.get_list.assert_not_called()


COST = module.PriceColumn(id="price_b2", label="Cost", source="Valuation Rate")
STORES = StockWarehouse(name="Stores - TC", company="Test Company", lft=2, rgt=3)


def bins(code, actual, stock_value, average_rate):
	return {"item_code": code, "actual": actual, "stock_value": stock_value, "average_rate": average_rate}


def test_the_valuation_rate_is_the_bins_rate_weighted_by_stock_in_the_warehouse_of_the_stock_columns(site):
	# BOLT: 3 at 1.00 and 1 at 5.00 -> (3 + 5) / 4.
	site.bins.return_value = [bins("BOLT", 4, 8, 3)]
	found = module.read_prices([COST], {"BOLT": part("BOLT"), "NUT": part("NUT")}, TODAY, STORES)
	assert found == {"price_b2": {"BOLT": 2.0}}
	assert site.bins.call_args.args[1] == {"item_codes": ("BOLT", "NUT"), "lft": 2, "rgt": 3}
	site.frappe.get_list.assert_not_called()


def test_with_no_stock_the_valuation_rate_is_the_plain_average_of_the_bins_and_zero_is_blank(site):
	site.bins.return_value = [bins("BOLT", 0, 0, 1.5), bins("NUT", 0, 0, 0), bins("WASHER", None, None, None)]
	parts = {code: part(code) for code in ("BOLT", "NUT", "WASHER", "SCREW")}
	assert module.read_prices([COST], parts, TODAY, None) == {"price_b2": {"BOLT": 1.5}}
	assert site.bins.call_args.args[1]["lft"] is None
