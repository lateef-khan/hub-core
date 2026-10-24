# License: MIT
"""The money columns a company adds to the grid, and their values.

The columns are rows of the **Item Explorer Settings** table "Money columns": a heading, and where the price comes
from: the Item's price in a Price List, or the Item's stock valuation rate in the warehouse of the stock columns. The
grid shows them right after Qty, on every row (top rows, lines of a BOM, alternatives). A row may name Roles: then a
user sees the column, and gets its values, only with one of those roles. A row with no Roles is seen by a user who may
read the prices it shows. A column a user may not see is never read, so its values never leave the server.
"""

from dataclasses import dataclass
from datetime import date

import frappe

from hub_erp.item_explorer.settings import SETTINGS
from hub_erp.item_explorer.stock import read_valuation_rates
from hub_erp.item_explorer.types.item_info import ItemInfo
from hub_erp.usage.types.stock_warehouse import StockWarehouse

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
	# The settings row names Roles and the user has one: the role, not the user's read permission on Item Price,
	# decides, so the prices are read without that permission.
	by_role: bool = False


def readable_columns() -> list[PriceColumn]:
	"""The money columns of the settings that this user may read, in the order of the settings. A row with Roles is
	for a user with one of them; a row with none, for a user who may read its prices (Item Price, or Bin)."""
	rows = frappe.get_cached_doc(SETTINGS).get("price_columns") or []
	allowed = {
		PRICE_LIST: bool(frappe.has_permission("Item Price", "read")),
		VALUATION_RATE: bool(frappe.has_permission("Bin", "read")),
	}
	user_roles = set(frappe.get_roles())
	columns = []
	for row in rows:
		if row.source == PRICE_LIST and not row.price_list:
			continue
		roles = role_names(getattr(row, "roles", None))
		if not (user_roles & roles if roles else allowed.get(row.source)):
			continue
		columns.append(
			PriceColumn(
				id=f"{ID_PREFIX}{row.name}",
				label=row.label,
				source=row.source,
				price_list=row.price_list or "",
				currency=_currency_of(row.price_list) if row.source == PRICE_LIST else "",
				by_role=bool(roles),
			)
		)
	return columns


def role_names(text: str | None) -> set[str]:
	"""The roles of a settings row's Roles field: one on each line, blank lines skipped."""
	return {line.strip() for line in (text or "").splitlines() if line.strip()}


def read_prices(
	columns: list[PriceColumn], items: dict[str, ItemInfo], today: date, warehouse: StockWarehouse | None
) -> dict[str, dict[str, float]]:
	"""The price of each part in each column, `{column id: {item code: price}}`. A part with no price in a column is
	left out of it. One query for each column, for all the parts at once. A Valuation Rate column reads the Bins of
	`warehouse` and the warehouses under it, as the stock columns do (None: every warehouse)."""
	if not items:
		return {}
	return {column.id: _price_of(column, items, today, warehouse) for column in columns}


def _price_of(
	column: PriceColumn, items: dict[str, ItemInfo], today: date, warehouse: StockWarehouse | None
) -> dict[str, float]:
	if column.source == VALUATION_RATE:
		return read_valuation_rates(list(items), warehouse)
	return _list_prices(column.price_list, items, today, column.by_role)


def _list_prices(price_list: str, items: dict[str, ItemInfo], today: date, by_role: bool) -> dict[str, float]:
	"""The Item Price of each part in the Price List that is for everyone, in the part's stock UOM and valid today. When
	more than one is valid, the one that began last wins. `by_role`: the column's Roles let the user see it, so the
	prices are read without the user's permissions (`frappe.get_all`); else with them (`frappe.get_list`)."""
	read = frappe.get_all if by_role else frappe.get_list
	rows = read(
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
