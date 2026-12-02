# License: MIT
"""Stops the ERP from adding an Item Price while a supplier's PI is validated.

With Stock Settings' "Auto insert Price List Rate if missing" on (the ERP's default), validating a Supplier
Quotation adds an Item Price at a line's rate when the price list has none
(`erpnext.stock.get_item_details.insert_item_price`). For a PI that is wrong: the unchecked price would sit
in the list, and the check would find the invoice's own price there and call it a Match. An accepted price is
written when a PI is applied. A Supplier Quotation that has a `purchase_order` is a PI, so for it the step
inserts nothing. Every other document, such as a plain quotation, a Sales Order or a Purchase Order, and
every other Stock Settings value, behave as the ERP has them.

The ERP's source is not ours to edit, so `install()` wraps `insert_item_price`. hooks.py runs it before every
web request and every background job (Data Import runs as one), as for the S3 fixes in `s3/`.
"""

import functools

import frappe

SUPPLIER_QUOTATION = "Supplier Quotation"
_MARK = "_hub_erp_skips_pi_item_price"


def is_pi(ctx) -> bool:
	"""True when the ERP is pricing a line of a Supplier Quotation that has a Purchase Order. `ctx` holds the
	quotation's own fields when the ERP validates it; a form that asks for a line's details sends only the
	quotation's name, so the saved quotation is read for it."""
	if ctx.get("doctype") != SUPPLIER_QUOTATION:
		return False
	if ctx.get("purchase_order"):
		return True
	name = ctx.get("name")
	return bool(name and frappe.db.get_value(SUPPLIER_QUOTATION, name, "purchase_order"))


def install() -> None:
	"""Makes the ERP's `insert_item_price` do nothing for a PI. Safe to call again. Does nothing on a bench
	without the ERP."""
	try:
		import erpnext.stock.get_item_details as get_item_details  # noqa: PLR0402
	except ModuleNotFoundError:
		return
	original = get_item_details.insert_item_price
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def insert_item_price(ctx):
		if is_pi(ctx):
			return None
		return original(ctx)

	setattr(insert_item_price, _MARK, True)
	get_item_details.insert_item_price = insert_item_price
