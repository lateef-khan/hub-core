# License: MIT
"""The price list's rate for a PI line, found by the ERP's own price lookup.

The price list is the supplier's `default_price_list`, else Buying Settings' `buying_price_list`. The lookup
is the one a Purchase Order uses (`erpnext.stock.get_item_details.get_price_list_rate_for`): the Item Price
of this supplier, or of no supplier, that is valid on the PI's date, in the line's unit. Its rate is in the
price list's currency, so it is converted to the PI's currency the way the ERP converts a line's price list
rate: times the price list's rate to the company currency, divided by the PI's rate to the company currency.
"""

import frappe
from frappe.utils import flt

BUYING_SETTINGS = "Buying Settings"
SUPPLIER = "Supplier"


def price_list_of(supplier: str) -> str | None:
	"""The supplier's default price list, else the default buying price list of Buying Settings."""
	return frappe.db.get_value(SUPPLIER, supplier, "default_price_list") or frappe.db.get_single_value(
		BUYING_SETTINGS, "buying_price_list"
	)


def list_rates(doc, rows) -> list[float | None]:
	"""The list rate of each of `rows` of the PI `doc`, in the PI's currency. None: no price on the list."""
	price_list = price_list_of(doc.supplier)
	if not price_list:
		frappe.msgprint(
			frappe._(
				"Supplier {0} has no default price list and Buying Settings has no default buying price list, so no price was checked."
			).format(doc.supplier),
			alert=True,
		)
		return [None] * len(rows)
	from erpnext.stock.get_item_details import (
		get_price_list_currency_and_exchange_rate,
		get_price_list_rate_for,
	)

	details = get_price_list_currency_and_exchange_rate(
		frappe._dict(
			doctype=doc.doctype,
			price_list=price_list,
			company=doc.company,
			transaction_date=doc.transaction_date,
			exchange_rate="for_buying",
		)
	)
	to_pi_currency = flt(details.plc_conversion_rate) / (flt(doc.conversion_rate) or 1)
	rates = []
	for row in rows:
		rate = get_price_list_rate_for(
			frappe._dict(
				price_list=price_list,
				supplier=doc.supplier,
				uom=row.uom,
				stock_uom=row.stock_uom,
				qty=row.qty,
				conversion_factor=row.conversion_factor,
				price_list_uom_dependant=details.price_list_uom_dependant,
				transaction_date=doc.transaction_date,
			),
			row.item_code,
		)
		rates.append(flt(rate) * to_pi_currency if rate else None)
	return rates
