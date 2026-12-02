# License: MIT
"""A price list's price for a line, by the ERP's own Item Price lookup, and the line's "Quick Price" pick.

`rate_on_list` is the ERP's `get_price_list_rate`, asked about another price list: the Item Price of the line's unit
(or the stock unit, times the conversion factor), valid on the order's date, for the customer or for anyone, then the
variant's template when the variant has none, and converted from the list's currency to the order's. It does not
write an Item Price, as the order's own price list lookup can: that happens only when the context has a rate.
"""

import json

import frappe
from erpnext.stock.get_item_details import get_price_list_rate
from frappe import _
from frappe.utils import flt

from hub_erp.price_floor.line_context import line_context


def rate_on_list(price_list: str, doc, row) -> float | None:
	"""The price of `row`'s item on `price_list`, for the line's unit and in the order's currency; None when the
	list has no price for it."""
	item = frappe.get_cached_doc("Item", row.item_code)
	context = line_context(doc, row)
	context.update(
		{
			# A line whose item was just picked may not have its unit yet.
			"stock_uom": context.stock_uom or item.stock_uom,
			"uom": context.uom or item.stock_uom,
			"conversion_factor": context.conversion_factor or 1,
			"price_list": price_list,
			# The ERP asks the new list's currency and rate, not the order's.
			"price_list_currency": None,
			"plc_conversion_rate": None,
			"rate": None,
		}
	)

	return get_price_list_rate(context, item).get("price_list_rate") or None


@frappe.whitelist()
def line_price(doc: str, child_name: str, price_list: str) -> float | None:
	"""The rate a line takes when a person picks `price_list` in its Quick Price: the item's price on that list for
	the line's unit and the order's currency, or None when the list has no price. `doc` is the order as the form has
	it, in JSON; `child_name` is the line."""
	order = frappe.get_doc(json.loads(doc))
	frappe.has_permission(order.doctype, "read", throw=True)
	frappe.has_permission("Item Price", "read", throw=True)

	row = next((line for line in order.get("items") if line.name == child_name), None)
	if row is None or not row.item_code:
		frappe.throw(_("Choose the item of the line first."))

	price = rate_on_list(price_list, order, row)
	return flt(price, row.precision("rate")) if price else None
