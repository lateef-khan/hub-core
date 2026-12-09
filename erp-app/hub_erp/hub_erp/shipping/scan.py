# License: MIT
"""The server side of the part scan (`public/js/part_scan.js`, the ERP's own `erpnext.utils.BarcodeScanner`).

The pack flow scans parts into two documents, one plug each: the draft Delivery Notes that "Print pick sheets" makes
(`actions.py`), and the ERP's own Pick List for a delivery in its Scan Mode. One scan counts one package: one unit, or
one pack when the Item Barcode has a UOM (a carton). The count (Scanned Qty on a Delivery Note, Picked Qty on a Pick
List) is in the Item's stock UOM and is compared with the line's Qty in Stock UOM (`stock_qty`), so a pack scan counts
what is in the pack. With Prompt Qty on, a scan asks how many packages. This file has these server sides:

- `scan_part`: what the scan box of either plug asks. A package's barcode is its part number (an Item Barcode equal to
  the item code), but the ERP's scan finds only an Item Barcode, a Serial No, a Batch or a Warehouse, never a plain item
  code. A part with no Item Barcode could not be scanned, so a typed part number counts as a scan too. The answer also
  carries `stock_qty_per_scan`: the stock units in one scan. The "No tracking" code (`NO_TRACKING_CODE`) is no part: the
  answer is `{"no_tracking": 1}`.
- `save_scan`: writes each accepted scan at once, a light write of the line's count (not a full save of the form, which
  would stall the form under a fast scanner), so a closed tab loses nothing. It keeps the scan rules (the line is on the
  document, the count never goes past the line) and the user's right to write the document. The last scan into a
  Pickup point's pick sheet (one that waits for hand-over) works its orders' stage out again: it is Ready for pickup.
- `scan_tracking` and `skip_tracking`: the tracking number scanned into a Delivery Note (the ERP's Transport Receipt
  No, `lr_no`) or a Pick List (Hub Core's own field, kept until the list's note is made) or the "No tracking" code or
  button. Both answer with the lines still short, which is what auto finish waits for (`public/js/pack_finish.js`).
  Another open pick sheet's number scanned for tracking opens that sheet. Its write (`write_tracking`) is also the
  shipped step's (`shipped.py`), so a note's tracking number has one writer. `still_short` answers the same lines with no
  write, so a sheet shown again puts the cursor where the next scan goes. All three take the DocType (a Delivery Note
  unless the call says Pick List).
- The finish of a Pick List is in `finish.py`.
- `check_scanned` (the Delivery Note `before_submit` hook): a note marked by "Print pick sheets" cannot be submitted
  until every stock line has its whole quantity scanned. A note made any other way is not checked. A Pick List has
  the ERP's own Scan Mode check instead (`pick_list.py` `validate_picked_items`).
- `open_by_scan`: a pick sheet's number, scanned anywhere in the Desk (`public/js/scan_to_open.js`), opens that sheet.
  A pick sheet is a draft document in the pack flow, as a plug (`FLOW`) says, that the user may read. The text must be
  the document's exact name: there is no search. The part scan box takes a sheet number too (`scan_part`).
"""

from html import escape

import frappe
from frappe import _
from frappe.utils import flt

from hub_erp.shipping.orders import HAND_OVER_FIELD, is_stock_item, refresh_orders
from hub_erp.shipping.stage import TOLERANCE

DELIVERY_NOTE = "Delivery Note"
DELIVERY_NOTE_ITEM = "Delivery Note Item"
PICK_LIST = "Pick List"
SCAN_FLAG = "ship_queue_scan"
SCAN_PART_FIELD = "ship_queue_scan_part"
SCAN_TRACKING_FIELD = "ship_queue_scan_tracking"
PROMPT_QTY_FIELD = "ship_queue_prompt_qty"
SCANNED_FIELD = "scanned_qty"
TARGET_FIELD = "stock_qty"
# The tracking number scanned into a pick sheet. A Delivery Note keeps it on the ERP's "Transport Receipt No" (Data, 140
# characters). A Pick List has no such field, so Hub Core's own holds it until the list's Delivery Note is made
# (`finish.py` copies it to that note).
TRACKING_FIELDS = {DELIVERY_NOTE: "lr_no", PICK_LIST: "ship_queue_tracking_no"}
TRACKING_LENGTH = 140
# The carrier, as a Link to a Supplier. A Pick List's is Hub Core's field; `finish.py` puts it on the note.
TRANSPORTER_FIELDS = {DELIVERY_NOTE: "transporter", PICK_LIST: "ship_queue_transporter"}
# The code a site prints on its pick sheet, as a barcode, for an order that goes with no carrier (docs/erp-app/ship-queue/tracking-and-finish.md).
NO_TRACKING_CODE = "NO-TRACKING"

# The open pick sheets: the drafts each plug has in the pack flow (the plugs' `in_flow` in `public/js/`).
FLOW = {
	DELIVERY_NOTE: {"docstatus": 0, SCAN_FLAG: 1},
	PICK_LIST: {"docstatus": 0, "purpose": "Delivery", "scan_mode": 1},
}

# The lines table of each plug: its DocType and the field a scan counts into.
LINES = {
	DELIVERY_NOTE: (DELIVERY_NOTE_ITEM, SCANNED_FIELD),
	PICK_LIST: ("Pick List Item", "picked_qty"),
}


@frappe.whitelist()
def scan_part(search_value: str, ctx=None) -> dict:
	"""The ERP's own scan of `search_value`; when it finds nothing, the Item whose code is the text, or {}."""
	from erpnext.stock.utils import scan_barcode

	if (search_value or "").strip() == NO_TRACKING_CODE:
		return {"no_tracking": 1}

	found = scan_barcode(search_value, ctx)
	if found:
		return {**found, "stock_qty_per_scan": stock_qty_per_scan(found.get("item_code"), found.get("uom"))}

	item_code = typed_part(search_value)
	if not item_code:
		# Not a part: the number of another pick sheet opens that sheet.
		route = sheet_route(search_value)
		return {"open_sheet": route} if route else {}

	frappe.has_permission("Item", "select", doc=item_code, throw=True)
	return {"item_code": item_code, "stock_qty_per_scan": 1}


def typed_part(text: str | None) -> str | None:
	"""The Item whose code is the text, or None."""
	return frappe.db.get_value("Item", (text or "").strip(), "name")


@frappe.whitelist()
def open_by_scan(text: str) -> list[str]:
	"""The Desk route of the open pick sheet whose exact name is `text`, or a refusal."""
	route = sheet_route(text)
	if not route:
		frappe.throw(_("No open pick sheet has this number."))

	return route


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


def short_lines(rows, count_field: str, counts: dict | None = None) -> list:
	"""The stock lines in `rows` that have less counted than their quantity. `counts` holds counts that are newer than
	the rows' own, by line name."""
	counts = counts or {}
	return [
		row
		for row in rows
		if is_stock_item(row.item_code)
		and flt(counts.get(row.name, row.get(count_field))) + TOLERANCE < flt(row.get(TARGET_FIELD))
	]


def check_scanned(doc, method=None) -> None:
	"""Delivery Note `before_submit`: refuses a marked note that has a stock line not fully scanned."""
	if not doc.get(SCAN_FLAG):
		return

	short = short_lines(doc.items, SCANNED_FIELD)
	if not short:
		return

	lines = "<br>".join(
		_("{0}: {1} of {2} scanned").format(
			escape(row.item_code), flt(row.get(SCANNED_FIELD)), flt(row.stock_qty)
		)
		for row in short
	)
	frappe.throw(_("Scan every part before you submit.<br>{0}").format(lines), title=_("Scan check"))


def require_open_sheet(doctype: str, name: str) -> None:
	"""Refuses unless `name` is a draft that its plug has in the pack flow and the user may write."""
	if doctype not in FLOW or frappe.db.get_value(doctype, {**FLOW[doctype], "name": name}, "name") != name:
		frappe.throw(_("This {0} is not open for scanning.").format(_(doctype)))

	frappe.has_permission(doctype, "write", doc=name, throw=True)


def short_names(doctype: str, name: str, counts: dict | None = None) -> list[str]:
	"""The names of the stock lines of the sheet that still have parts to scan."""
	line_doctype, count_field = LINES[doctype]
	rows = frappe.get_all(
		line_doctype,
		filters={"parent": name, "parenttype": doctype},
		fields=["name", "item_code", TARGET_FIELD, count_field],
		order_by="idx",
	)
	return [row.name for row in short_lines(rows, count_field, counts)]


@frappe.whitelist()
def save_scan(doctype: str, name: str, row: str, qty: float) -> dict:
	"""Adds the `qty` stock units of an accepted scan to the count of line `row` of the open pick sheet, with a light
	write of that one field (no save of the document, so its `modified` stays and the open form can still save).
	Answers with the line's new count and the names of the lines still short.

	The rules of the scan hold here too, whatever the browser sent: the line is on this sheet, the sheet is open and
	the user may write it, and the count never goes past the line's quantity in stock units."""
	require_open_sheet(doctype, name)
	line_doctype, count_field = LINES[doctype]
	line = frappe.db.get_value(
		line_doctype,
		{"name": row, "parent": name, "parenttype": doctype},
		["item_code", TARGET_FIELD, count_field],
		as_dict=True,
	)
	if not line:
		frappe.throw(_("This line is not on this {0}.").format(_(doctype)))

	qty = flt(qty)
	left = flt(line.get(TARGET_FIELD)) - flt(line.get(count_field))
	if qty <= 0 or qty > left + TOLERANCE:
		frappe.throw(_("{0} is more than the {1} left to scan on this line.").format(f"{qty:g}", f"{left:g}"))

	count = flt(line.get(count_field)) + qty
	frappe.db.set_value(line_doctype, row, count_field, count, update_modified=False)
	frappe.clear_document_cache(doctype, name)

	short = short_names(doctype, name, {row: count})
	# The light write runs no `on_change`, so a note that waits for hand-over is Ready for pickup only when we say so.
	if doctype == DELIVERY_NOTE and not short and is_hand_over(name):
		refresh_orders(
			frappe.get_all(
				DELIVERY_NOTE_ITEM,
				filters={"parent": name, "parenttype": DELIVERY_NOTE},
				pluck="against_sales_order",
			)
		)

	return {"count": count, "short": short}


def is_hand_over(name: str) -> bool:
	"""True when the draft Delivery Note waits for hand-over: it is a Pickup point's pick sheet (`actions.py`)."""
	return bool(frappe.db.get_value(DELIVERY_NOTE, {"name": name, HAND_OVER_FIELD: 1}, "name"))


@frappe.whitelist()
def still_short(name: str, doctype: str = DELIVERY_NOTE) -> dict:
	"""The lines of an open pick sheet still short, with no write: the browser asks when the sheet is shown, to put the
	cursor where the next scan goes. A service line needs no scan (`short_lines`)."""
	require_open_sheet(doctype, name)
	return {"short": short_names(doctype, name)}


@frappe.whitelist()
def scan_tracking(name: str, text: str, doctype: str = DELIVERY_NOTE) -> dict:
	"""A scan in a pick sheet's Scan Tracking box. The "No tracking" code gives no number (`skip_tracking`). Any
	other text is the tracking number and is written at once (a Delivery Note's Transport Receipt No, a Pick List's
	own field), unless it is an obvious mis-scan: this sheet's number or a part. Answers with the lines still short.
	The number of another open pick sheet answers `open_sheet` (its route), as `scan_part` does, so the packer can
	stop and scan the next sheet."""
	require_open_sheet(doctype, name)
	text = (text or "").strip()
	if not text:
		frappe.throw(_("Scan the tracking number."))

	if text == NO_TRACKING_CODE:
		return skip_tracking(name, doctype)

	if text == name:
		frappe.throw(_("{0} is a pick sheet number, not a tracking number.").format(text))

	route = sheet_route(text)
	if route:
		return {"open_sheet": route}

	write_tracking(doctype, name, text)
	return {"tracking": text, "short": short_names(doctype, name)}


def write_tracking(doctype: str, name: str, text: str) -> None:
	"""Writes the tracking number on the draft sheet, unless it is a part or too long. The one writer of a sheet's
	tracking number: the Scan Tracking box, and the shipped step (`shipped.py`), whose note may be no pick sheet."""
	from erpnext.stock.utils import scan_barcode

	if scan_barcode(text) or typed_part(text):
		frappe.throw(_("{0} is a part, not a tracking number.").format(text))

	if len(text) > TRACKING_LENGTH:
		frappe.throw(_("A tracking number has at most {0} characters.").format(TRACKING_LENGTH))

	frappe.db.set_value(doctype, name, TRACKING_FIELDS[doctype], text, update_modified=False)
	frappe.clear_document_cache(doctype, name)


@frappe.whitelist()
def skip_tracking(name: str, doctype: str = DELIVERY_NOTE) -> dict:
	"""The "No tracking" code or button: the order goes with no carrier. Nothing is written; the browser remembers it
	until the sheet is finished. Answers with the lines still short."""
	require_open_sheet(doctype, name)
	return {"no_tracking": 1, "short": short_names(doctype, name)}
