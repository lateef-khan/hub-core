# License: MIT
"""The server side of the part scan (`public/js/part_scan.js`, ERPNext's own `erpnext.utils.BarcodeScanner`).

The pack flow scans parts into two documents, one plug each: the draft Delivery Notes that "Print pick sheets" makes
(`actions.py`), and ERPNext's own Pick List for a delivery in its Scan Mode. One scan counts one package: one unit, or
one pack when the Item Barcode has a UOM (a carton). The count (Scanned Qty on a Delivery Note, Picked Qty on a Pick
List) is in the Item's stock UOM and is compared with the line's Qty in Stock UOM (`stock_qty`), so a pack scan counts
what is in the pack. With Prompt Qty on, a scan asks how many packages. This file has three server sides:

- `scan_part`: what the scan box of either plug asks. A package's barcode is its part number (an Item Barcode equal to
  the item code), but ERPNext's scan finds only an Item Barcode, a Serial No, a Batch or a Warehouse, never a plain item
  code. A part with no Item Barcode could not be scanned, so a typed part number counts as a scan too. The answer also
  carries `stock_qty_per_scan`: the stock units in one scan.
- `check_scanned` (the Delivery Note `before_submit` hook): a note marked by "Print pick sheets" cannot be submitted
  until every stock line has its whole quantity scanned. A note made any other way is not checked. A Pick List has
  ERPNext's own Scan Mode check instead (`pick_list.py` `validate_picked_items`).
- `open_by_scan`: a pick sheet's number, scanned anywhere in the Desk (`public/js/scan_to_open.js`), opens that sheet.
  A pick sheet is a draft document in the pack flow, as a plug (`FLOW`) says, that the user may read. The text must be
  the document's exact name: there is no search. The part scan box takes a sheet number too (`scan_part`), and so does
  the top search bar (`awesomebar_hint`, Frappe 16's `awesomebar_search` hook), which offers the sheet to pick.
"""

from html import escape

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.shipping.orders import is_stock_item
from hub_erp.shipping.stage import TOLERANCE

DELIVERY_NOTE = "Delivery Note"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
PICK_LIST = "Pick List"
SCAN_FLAG = "ship_queue_scan"
SCAN_PART_FIELD = "ship_queue_scan_part"
PROMPT_QTY_FIELD = "ship_queue_prompt_qty"
SCANNED_FIELD = "scanned_qty"

# The open pick sheets: the drafts each plug has in the pack flow (the plugs' `in_flow` in `public/js/`).
FLOW = {
	DELIVERY_NOTE: {"docstatus": 0, SCAN_FLAG: 1},
	PICK_LIST: {"docstatus": 0, "purpose": "Delivery", "scan_mode": 1},
}


@frappe.whitelist()
def scan_part(search_value: str, ctx=None) -> dict:
	"""ERPNext's own scan of `search_value`; when it finds nothing, the Item whose code is the text, or {}."""
	from erpnext.stock.utils import scan_barcode

	found = scan_barcode(search_value, ctx)
	if found:
		return {**found, "stock_qty_per_scan": stock_qty_per_scan(found.get("item_code"), found.get("uom"))}

	item_code = frappe.db.get_value("Item", (search_value or "").strip(), "name")
	if not item_code:
		# Not a part: the number of another pick sheet opens that sheet.
		route = sheet_route(search_value)
		return {"open_sheet": route} if route else {}

	frappe.has_permission("Item", "select", doc=item_code, throw=True)
	return {"item_code": item_code, "stock_qty_per_scan": 1}


@frappe.whitelist()
def open_by_scan(text: str) -> list[str]:
	"""The Desk route of the open pick sheet whose exact name is `text`, or a refusal."""
	route = sheet_route(text)
	if not route:
		frappe.throw(_("No open pick sheet has this number."))

	return route


def awesomebar_hint(txt: str) -> list[dict]:
	"""Frappe 16's `awesomebar_search` hook: the top search bar offers the sheet whose number is typed in it."""
	route = sheet_route(txt)
	return (
		[{"label": txt.strip(), "description": _("Open pick sheet"), "route": route, "index": 200}]
		if route
		else []
	)


def sheet_route(text: str | None) -> list[str] | None:
	"""The route of the open pick sheet named `text` that the user may read, or None. A sheet the user may not read
	is answered like one that is not there."""
	name = (text or "").strip()
	if not name:
		return None

	for doctype, filters in FLOW.items():
		# The database compares names loosely (case, trailing spaces); a scan must be the exact name.
		if frappe.db.get_value(doctype, {**filters, "name": name}, "name") == name and frappe.has_permission(
			doctype, "read", doc=name
		):
			return ["Form", doctype, name]

	return None


def stock_qty_per_scan(item_code: str | None, uom: str | None) -> float:
	"""The stock units in one package of the Item Barcode's UOM; 1 for a barcode with no UOM or a UOM the Item has
	no conversion for."""
	if not item_code or not uom:
		return 1

	return (
		flt(
			frappe.db.get_value(
				"UOM Conversion Detail", {"parent": item_code, "uom": uom}, "conversion_factor"
			)
		)
		or 1
	)


def check_scanned(doc, method=None) -> None:
	"""Delivery Note `before_submit`: refuses a marked note that has a stock line not fully scanned."""
	if not doc.get(SCAN_FLAG):
		return

	short = [
		row
		for row in doc.items
		if is_stock_item(row.item_code) and flt(row.get(SCANNED_FIELD)) + TOLERANCE < flt(row.stock_qty)
	]
	if not short:
		return

	lines = "<br>".join(
		_("{0}: {1} of {2} scanned").format(
			escape(row.item_code), flt(row.get(SCANNED_FIELD)), flt(row.stock_qty)
		)
		for row in short
	)
	frappe.throw(_("Scan every part before you submit.<br>{0}").format(lines), title=_("Scan check"))
