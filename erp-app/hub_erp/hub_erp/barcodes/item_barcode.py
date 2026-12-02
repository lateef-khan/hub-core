# License: MIT
"""Gives a stock Item an Item Barcode equal to its item code, when the setting is on.

The ERP's scan field (`erpnext.stock.utils.scan_barcode`) finds an Item Barcode, a Serial No, a Batch or a
Warehouse. It never finds a plain item code, so a part scanned in a Pick List needs a barcode row to be found.
The setting is Stock Settings `barcode_from_item_code` (`apply.py`). It is off until someone turns it on.

The row has no Barcode Type: the ERP only checks a code that has one, and its types (EAN, UPC and so on) are
number formats that an item code does not follow. The label prints draw the code as Code 128, which carries
any text (`label_formats.py`).
"""

import frappe

STOCK_SETTINGS = "Stock Settings"
ITEM_BARCODE = "Item Barcode"
SETTING = "barcode_from_item_code"


def add_item_code_barcode(doc, method=None) -> bool:
	"""The `before_validate` hook of Item, before the ERP's own barcode check. Returns True when it added the row.

	It adds nothing to an Item that is not a stock Item, is a template, or has a barcode already, and nothing when
	another Item holds that barcode: the save then goes on without it, since the ERP would refuse the duplicate.
	"""
	if not frappe.db.get_single_value(STOCK_SETTINGS, SETTING):
		return False
	if not doc.is_stock_item or doc.has_variants or doc.barcodes or not doc.item_code:
		return False
	if frappe.db.exists(ITEM_BARCODE, {"barcode": doc.item_code, "parent": ["!=", doc.name or ""]}):
		return False
	doc.append("barcodes", {"barcode": doc.item_code})
	return True
