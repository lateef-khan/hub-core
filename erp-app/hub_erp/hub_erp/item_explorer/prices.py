# License: MIT
"""The money columns a company adds to the grid, and their values.

The columns are rows of the **Item Explorer Settings** table "Money columns": a heading, and where the price comes
from: the Item's price in a Price List, or the Valuation Rate of the Item. The grid shows them right after Qty, on every
row (top rows, lines of a BOM, alternatives). A user sees a column only when the user may read the prices it shows.
"""

from dataclasses import dataclass
from datetime import date

import frappe

from hub_erp.item_explorer.settings import SETTINGS
from hub_erp.item_explorer.types.item_info import ItemInfo

PRICE_LIST = "Price List"
VALUATION_RATE = "Valuation Rate"
# A column's id (its fieldname in a row) is this and the settings row's name, so it stays the same when rows come and go.
ID_PREFIX = "price_"


@dataclass(frozen=True)
class PriceColumn:
	id: str
	label: str
	source: str
	price_list: str = ""
	# What the amounts are in; blank for the default currency of the site.
	currency: str = ""


def readable_columns() -> list[PriceColumn]:
	"""The money columns of the settings that this user may read, in the order of the settings."""
	rows = frappe.get_cached_doc(SETTINGS).get("price_columns") or []
	allowed = {PRICE_LIST: _may_read_price_lists(), VALUATION_RATE: _may_read_valuation_rate()}
	return [
		PriceColumn(
			id=f"{ID_PREFIX}{row.name}",
			label=row.label,
			source=row.source,
			price_list=row.price_list or "",
			currency=_currency_of(row.price_list) if row.source == PRICE_LIST else "",
		)
		for row in rows
		if allowed.get(row.source) and (row.source != PRICE_LIST or row.price_list)
	]


def read_prices(
	columns: list[PriceColumn], items: dict[str, ItemInfo], today: date
) -> dict[str, dict[str, float]]:
	"""The price of each part in each column, `{column id: {item code: price}}`. A part with no price in a column is
	left out of it. One query for each column, for all the parts at once."""
	if not items:
		return {}
	return {column.id: _price_of(column, items, today) for column in columns}


def _price_of(column: PriceColumn, items: dict[str, ItemInfo], today: date) -> dict[str, float]:
	if column.source == VALUATION_RATE:
		return _valuation_rates(list(items))
	return _list_prices(column.price_list, items, today)


def _valuation_rates(item_codes: list[str]) -> dict[str, float]:
	rows = frappe.get_list(
		"Item", filters={"name": ["in", item_codes]}, fields=["name", "valuation_rate"], limit_page_length=0
	)
	return {row["name"]: float(row["valuation_rate"]) for row in rows if row["valuation_rate"]}


def _list_prices(price_list: str, items: dict[str, ItemInfo], today: date) -> dict[str, float]:
	"""The Item Price of each part in the Price List that is for everyone, in the part's stock UOM and valid today. When
	more than one is valid, the one that began last wins."""
	rows = frappe.get_list(
		"Item Price",
		filters={
			"item_code": ["in", list(items)],
			"price_list": price_list,
			"customer": ["is", "not set"],
			"supplier": ["is", "not set"],
			"batch_no": ["is", "not set"],
		},
		fields=["item_code", "price_list_rate", "uom", "valid_from", "valid_upto"],
		limit_page_length=0,
	)
	found: dict[str, tuple[date, float]] = {}
	for row in rows:
		item = items[row["item_code"]]
		if row["uom"] and row["uom"] != item.stock_uom:
			continue
		began = row["valid_from"] or date.min
		if began > today or (row["valid_upto"] and row["valid_upto"] < today):
			continue
		if row["item_code"] not in found or began > found[row["item_code"]][0]:
			found[row["item_code"]] = (began, float(row["price_list_rate"] or 0))
	return {code: price for code, (_, price) in found.items()}


def _currency_of(price_list: str) -> str:
	return frappe.get_cached_value("Price List", price_list, "currency") or ""


def _may_read_price_lists() -> bool:
	return bool(frappe.has_permission("Item Price", "read"))


def _may_read_valuation_rate() -> bool:
	"""Whether the user may read the Valuation Rate field of Item (a company can put it at a higher permission level)."""
	meta = frappe.get_meta("Item")
	field = meta.get_field("valuation_rate")
	return bool(field) and (field.permlevel or 0) in meta.get_permlevel_access("read")
