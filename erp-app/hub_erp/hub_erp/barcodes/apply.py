# License: MIT
"""Makes the barcode setting and the label Print Formats, on every install and migrate of hub_erp (`hooks.py`).

- Stock Settings `barcode_from_item_code`, a checkbox that is off. While it is on, saving a stock Item that has no
  barcode gives it one equal to its item code (`item_barcode.py`).
- The Part Label and Bin Label Print Formats, made once (`label_formats.py`).

It does nothing on a site without the ERP, which has no Stock Settings. A second run saves nothing.
"""

import frappe

from hub_erp.barcodes.item_barcode import SETTING, STOCK_SETTINGS
from hub_erp.barcodes.label_formats import apply_label_formats
from hub_erp.shared.ensure_document import ensure_document

ERPNEXT_APP = "erpnext"
# The last field of Stock Settings' "Item Defaults" section (the ERP version 16).
ANCHOR = "valuation_method"
CUSTOM_FIELD = {
	"dt": STOCK_SETTINGS,
	"fieldname": SETTING,
	"fieldtype": "Check",
	"label": "Give Each Stock Item a Barcode From Its Item Code",
	"insert_after": ANCHOR,
	"default": "0",
	"description": (
		"When on, saving a stock item that has no barcode gives it one equal to its item code, "
		"so a scan field finds the item by its code."
	),
}


def apply_barcodes() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns what it made, or an empty list."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	made = []
	if ensure_document("Custom Field", f"{STOCK_SETTINGS}-{SETTING}", CUSTOM_FIELD):
		made.append(f"{STOCK_SETTINGS}.{SETTING}")
	return made + apply_label_formats()
