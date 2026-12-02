# License: MIT
"""The starting label Print Formats, made once: a part label for Item and a bin label for Warehouse.

Each draws its code with the same `<svg data-barcode-value>` tag that the framework's own Barcode field prints, and
the framework's print page draws it as Code 128 (JsBarcode, `frappe/public/js/print.bundle.js`). The part label codes
the item code, which is what the Item Barcode row holds (`item_barcode.py`). The bin label codes the Warehouse
name, which is what a scan finds a Warehouse by (`erpnext.stock.utils.scan_barcode`).

The first run makes the two formats that are missing. After it a site default records it, and nothing here
runs again: a format a user edited, renamed or deleted is left as it is.
"""

import frappe

PRINT_FORMAT = "Print Format"
LABELS_MADE = "hub_erp_barcode_labels_made"
# The barcode is drawn with `width` 2 (JsBarcode's bar width in pixels) so a long code still fits a label.
BARCODE_OPTIONS = '{"format": "CODE128", "width": 2, "height": 60, "displayValue": false, "margin": 0}'
STYLE = """
.hub-label { text-align: center; page-break-inside: avoid; padding: 4mm; }
.hub-label svg { width: 100%; max-height: 22mm; }
.hub-label .code { font-size: 14pt; font-weight: bold; word-break: break-all; }
.hub-label .name { font-size: 10pt; }
"""
PART_LABEL_HTML = f"""<style>{STYLE}</style>
<div class="hub-label">
	<svg data-barcode-value="{{{{ doc.item_code | e }}}}" data-options='{BARCODE_OPTIONS}'></svg>
	<div class="code">{{{{ doc.item_code | e }}}}</div>
	<div class="name">{{{{ doc.item_name | e }}}}</div>
</div>
"""
BIN_LABEL_HTML = f"""<style>{STYLE}</style>
<div class="hub-label">
	<svg data-barcode-value="{{{{ doc.name | e }}}}" data-options='{BARCODE_OPTIONS}'></svg>
	<div class="code">{{{{ doc.name | e }}}}</div>
</div>
"""
LABELS = (
	{"name": "Part Label", "doc_type": "Item", "html": PART_LABEL_HTML},
	{"name": "Bin Label", "doc_type": "Warehouse", "html": BIN_LABEL_HTML},
)


def apply_label_formats() -> list[str]:
	"""Runs from `apply.apply_barcodes`. Returns the names it made; once the site default is set, it does nothing."""
	if frappe.db.get_default(LABELS_MADE):
		return []
	made = []
	for label in LABELS:
		if frappe.db.exists(PRINT_FORMAT, label["name"]):
			continue
		frappe.get_doc(
			{
				"doctype": PRINT_FORMAT,
				"name": label["name"],
				"doc_type": label["doc_type"],
				"module": "Hub ERP",
				"standard": "No",
				"custom_format": 1,
				"print_format_type": "Jinja",
				"html": label["html"],
			}
		).insert()
		made.append(label["name"])
	frappe.db.set_default(LABELS_MADE, "1")
	return made
