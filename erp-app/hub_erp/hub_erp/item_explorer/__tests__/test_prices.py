# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.item_explorer import prices as module
from hub_erp.item_explorer.types.item_info import ItemInfo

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


def setting(name, label, source, price_list=""):
	return SimpleNamespace(name=name, label=label, source=source, price_list=price_list)


@pytest.fixture
def site():
	"""What the money columns read from ERPNext, made up. `site.rows` are the settings rows."""
	site = SimpleNamespace(rows=[], may_read_prices=True, valuation_permlevel=0, readable_levels=[0])
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_cached_doc.return_value.get.side_effect = lambda field: site.rows
		frappe.has_permission.side_effect = lambda doctype, ptype: site.may_read_prices
		frappe.get_cached_value.return_value = "USD"
		meta = frappe.get_meta.return_value
		meta.get_field.side_effect = lambda name: SimpleNamespace(permlevel=site.valuation_permlevel)
		meta.get_permlevel_access.side_effect = lambda ptype: site.readable_levels
		site.frappe = frappe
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
	site.may_read_prices = False
	assert [c.label for c in module.readable_columns()] == ["Cost"]


def test_a_user_who_may_not_read_the_valuation_rate_field_gets_no_valuation_rate_column(site):
	site.rows = [setting("a1", "Dealer", "Price List", "Dealer"), setting("b2", "Cost", "Valuation Rate")]
	site.valuation_permlevel = 1
	assert [c.label for c in module.readable_columns()] == ["Dealer"]
	site.readable_levels = [0, 1]
	assert [c.label for c in module.readable_columns()] == ["Dealer", "Cost"]


def test_a_row_with_no_price_list_is_no_column(site):
	site.rows = [setting("a1", "Dealer", "Price List", "")]
	assert module.readable_columns() == []


def test_a_site_with_no_money_columns_reads_no_prices(site):
	assert module.readable_columns() == []
	assert module.read_prices([], {"BOLT": part("BOLT")}, TODAY) == {}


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
		[DEALER], {"BOLT": part("BOLT"), "NUT": part("NUT"), "WASHER": part("WASHER")}, TODAY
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
	assert module.read_prices([DEALER], parts, TODAY) == {"price_a1": {"SCREW": 1.0}}


def test_when_two_prices_are_valid_the_one_that_began_last_wins(site):
	site.frappe.get_list.return_value = [
		price("BOLT", 1, valid_from=date(2026, 1, 1)),
		price("BOLT", 3, valid_from=date(2026, 9, 1)),
		price("BOLT", 2, valid_from=date(2026, 5, 1)),
		price("NUT", 5),
		price("NUT", 6, valid_from=date(2026, 1, 1)),
	]
	found = module.read_prices([DEALER], {"BOLT": part("BOLT"), "NUT": part("NUT")}, TODAY)
	assert found == {"price_a1": {"BOLT": 3.0, "NUT": 6.0}}


def test_the_valuation_rate_is_the_field_of_the_item_and_a_part_with_none_has_no_value(site):
	site.frappe.get_list.return_value = [
		{"name": "BOLT", "valuation_rate": 1.25},
		{"name": "NUT", "valuation_rate": 0},
	]
	cost = module.PriceColumn(id="price_b2", label="Cost", source="Valuation Rate")
	found = module.read_prices([cost], {"BOLT": part("BOLT"), "NUT": part("NUT")}, TODAY)
	assert found == {"price_b2": {"BOLT": 1.25}}
	assert site.frappe.get_list.call_args.args == ("Item",)
