# License: MIT
"""The dated prices Apply writes to the Item Price list.

An accepted price never overwrites one. It is a new Item Price row that starts on the PI's date, and the row
the supplier had until then ends the day before. The ERP's price lookup takes the newest row valid on the
date asked (`erpnext/stock/get_item_details.py`, `get_item_price`), so a date before the PI still finds the
old price and a date from the PI on finds the new one. Stock Settings' `update_existing_price_list_rate`,
which overwrites a price in place, is left alone.

The ERP's Item Price `before_save` puts the supplier in `reference` on every buying row, so the PI goes in
`note`.
"""

from datetime import date, timedelta

import frappe
from frappe.utils import getdate

from hub_erp.purchasing.types.pi_apply_error import PiApplyError
from hub_erp.purchasing.types.pi_line import PiLine, PriceChange, PriceRow

ITEM_PRICE = "Item Price"
PRICE_LIST = "Price List"
SUPPLIER = "Supplier"
BUYING_SETTINGS = "Buying Settings"
RATE_PLACES = 6


def plan_price_change(rows: list[PriceRow], rate: float, pi_date: date) -> PriceChange | None:
	"""The new row for `rate` from `pi_date`, given the supplier's rows for the item. None: nothing to
	write, because the price in force on that day is `rate` already (or an earlier Apply wrote it)."""
	if any(row.valid_from == pi_date for row in rows):
		if any(_same(row.rate, rate) for row in rows if row.valid_from == pi_date):
			return None
		raise PiApplyError(
			frappe._(
				"A price for this item starts on {0} already, and it is not {1}. Change the PI's date."
			).format(pi_date, rate)
		)
	in_force = [
		row
		for row in rows
		if (row.valid_from is None or row.valid_from < pi_date)
		and (row.valid_upto is None or row.valid_upto >= pi_date)
	]
	current = max(in_force, key=lambda row: row.valid_from or date.min, default=None)
	if current is not None and _same(current.rate, rate):
		return None
	later = [row.valid_from for row in rows if row.valid_from and row.valid_from > pi_date]
	day = timedelta(days=1)
	return PriceChange(
		rate=rate,
		valid_from=pi_date,
		valid_upto=min(later) - day if later else None,
		close=tuple((row.name, pi_date - day) for row in in_force),
	)


def price_list_for(supplier: str) -> str:
	"""The list the PI check reads and Apply writes: the supplier's default, else Buying Settings' buying list."""
	price_list = frappe.db.get_value(SUPPLIER, supplier, "default_price_list") or frappe.db.get_single_value(
		BUYING_SETTINGS, "buying_price_list"
	)
	if not price_list:
		raise PiApplyError(
			frappe._(
				"There is no price list for supplier {0}. Set its Default Price List, or the Buying Settings buying list."
			).format(supplier)
		)
	return price_list


def check_price_list(price_list: str, currency: str) -> None:
	"""A price goes only to an enabled buying list in the PI's own currency."""
	found = frappe.db.get_value(PRICE_LIST, price_list, ["enabled", "buying", "currency"], as_dict=True)
	if not found or not found.enabled or not found.buying or found.currency != currency:
		raise PiApplyError(
			frappe._("Price list {0} must be an enabled buying list in {1} to take the PI's prices.").format(
				price_list, currency
			)
		)


def record_price(line: PiLine, supplier: str, price_list: str, pi_date: date, note: str) -> bool:
	"""Writes `line`'s rate as a new dated Item Price and ends the row before it. Returns whether it wrote one."""
	rows = _supplier_rows(line, supplier, price_list)
	change = plan_price_change(rows, line.rate, pi_date)
	if change is None:
		return False
	for name, last_day in change.close:
		price = frappe.get_doc(ITEM_PRICE, name)
		price.valid_upto = last_day
		price.save()
	frappe.get_doc(
		{
			"doctype": ITEM_PRICE,
			"price_list": price_list,
			"item_code": line.item_code,
			"uom": line.uom,
			"supplier": supplier,
			"price_list_rate": change.rate,
			"valid_from": change.valid_from,
			"valid_upto": change.valid_upto,
			"note": note,
		}
	).insert()
	return True


def _supplier_rows(line: PiLine, supplier: str, price_list: str) -> list[PriceRow]:
	"""The supplier's own rows for the item and unit, not a batch's and not a packing unit's."""
	found = frappe.get_all(
		ITEM_PRICE,
		filters={
			"price_list": price_list,
			"item_code": line.item_code,
			"uom": line.uom,
			"supplier": supplier,
		},
		fields=["name", "price_list_rate", "valid_from", "valid_upto", "batch_no", "packing_unit"],
	)
	return [
		PriceRow(
			name=row.name,
			rate=row.price_list_rate,
			valid_from=_date(row.valid_from),
			valid_upto=_date(row.valid_upto),
		)
		for row in found
		if not row.batch_no and not row.packing_unit
	]


def _date(value) -> date | None:
	return getdate(value) if value else None


def _same(a: float, b: float) -> bool:
	return round(a or 0, RATE_PLACES) == round(b or 0, RATE_PLACES)
