# License: MIT
"""The part scan check of the draft Delivery Notes that "Print pick sheets" makes (`actions.py`).

The packer scans each part's package into the note (`public/js/delivery_note_scan.js`, ERPNext's own
`erpnext.utils.BarcodeScanner`), and each scan adds one to the line's Scanned Qty. This file has the two server sides:

- `scan_part`: what the scan box asks. A package's barcode is its part number (an Item Barcode equal to the item
  code), but ERPNext's scan finds only an Item Barcode, a Serial No, a Batch or a Warehouse, never a plain item code.
  A part with no Item Barcode could not be scanned, so a typed part number counts as a scan too.
- `check_scanned` (the Delivery Note `before_submit` hook): a note marked by "Print pick sheets" cannot be submitted
  until every stock line has its whole quantity scanned. A note made any other way is not checked.
"""

from html import escape

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.shipping.orders import is_stock_item

DELIVERY_NOTE = "Delivery Note"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
SCAN_FLAG = "ship_queue_scan"
SCAN_PART_FIELD = "ship_queue_scan_part"
SCANNED_FIELD = "scanned_qty"


@frappe.whitelist()
def scan_part(search_value: str, ctx=None) -> dict:
	"""ERPNext's own scan of `search_value`; when it finds nothing, the Item whose code is the text, or {}."""
	from erpnext.stock.utils import scan_barcode

	found = scan_barcode(search_value, ctx)
	if found:
		return found

	item_code = frappe.db.get_value("Item", (search_value or "").strip(), "name")
	if not item_code:
		return {}

	frappe.has_permission("Item", "select", doc=item_code, throw=True)
	return {"item_code": item_code}


def check_scanned(doc, method=None) -> None:
	"""Delivery Note `before_submit`: refuses a marked note that has a stock line not fully scanned."""
	if not doc.get(SCAN_FLAG):
		return

	short = [
		row
		for row in doc.items
		if is_stock_item(row.item_code) and flt(row.get(SCANNED_FIELD)) < flt(row.qty)
	]
	if not short:
		return

	lines = "<br>".join(
		_("{0}: {1} of {2} scanned").format(escape(row.item_code), flt(row.get(SCANNED_FIELD)), flt(row.qty))
		for row in short
	)
	frappe.throw(_("Scan every part before you submit.<br>{0}").format(lines), title=_("Scan check"))
