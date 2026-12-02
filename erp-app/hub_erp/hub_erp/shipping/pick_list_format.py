# License: MIT
"""A Print Format for the ERP's Pick List that prints the list's name as a barcode, so scanning the paper opens the
list (`scan.py` `open_by_scan`, `public/js/scan_to_open.js`). The ERP's standard Pick List format has no barcode.

It draws the code with the same `<svg data-barcode-value>` tag that the framework's own Barcode field prints; the framework's print
page draws it as Code 128. The format is printed with Chrome, because the default PDF generator does not run that script,
so the PDF would have no barcode. Below it the lines are listed in the order of the list, each with its bin (warehouse),
part and quantity, so the picker walks the bins. A company that wants another layout makes its own Print Format with
the same tag. It is made once, when missing, and it is not made the default: choose it in the Pick List's print
view, or set it as the default on Pick List (Customize Form). After the first run a site default records it, so a format a user edited, renamed or deleted
is left as it is.
"""

import frappe

from hub_erp.barcodes.label_formats import BARCODE_OPTIONS

PRINT_FORMAT = "Print Format"
NAME = "Pick List Barcode"
MADE = "hub_erp_pick_list_format_made"
HTML = f"""<style>
.hub-pick-list .barcode {{ text-align: center; page-break-inside: avoid; }}
.hub-pick-list svg {{ width: 60%; max-height: 22mm; }}
.hub-pick-list .code {{ font-size: 14pt; font-weight: bold; text-align: center; word-break: break-all; }}
.hub-pick-list table {{ width: 100%; margin-top: 6mm; border-collapse: collapse; }}
.hub-pick-list th, .hub-pick-list td {{ border-bottom: 1px solid #999; padding: 2mm; text-align: left; }}
</style>
<div class="hub-pick-list">
	<div class="barcode">
		<svg data-barcode-value="{{{{ doc.name | e }}}}" data-options='{BARCODE_OPTIONS}'></svg>
	</div>
	<div class="code">{{{{ doc.name | e }}}}</div>
	<table>
		<thead>
			<tr><th>{{{{ _("Bin") }}}}</th><th>{{{{ _("Part") }}}}</th><th>{{{{ _("Description") }}}}</th><th>{{{{ _("Qty") }}}}</th></tr>
		</thead>
		<tbody>
			{{% for row in doc.locations %}}
			<tr>
				<td>{{{{ (row.warehouse or "") | e }}}}</td>
				<td>{{{{ row.item_code | e }}}}</td>
				<td>{{{{ (row.item_name or "") | e }}}}</td>
				<td>{{{{ "%g" | format(row.stock_qty or 0) }}}} {{{{ (row.stock_uom or "") | e }}}}</td>
			</tr>
			{{% endfor %}}
		</tbody>
	</table>
</div>
"""


def apply_pick_list_format() -> list[str]:
	"""Runs from `apply.apply_shipping`. Returns the name it made; once the site default is set, it does nothing."""
	if frappe.db.get_default(MADE):
		return []

	made = []
	if not frappe.db.exists(PRINT_FORMAT, NAME):
		frappe.get_doc(
			{
				"doctype": PRINT_FORMAT,
				"name": NAME,
				"doc_type": "Pick List",
				"module": "Hub ERP",
				"standard": "No",
				"custom_format": 1,
				"print_format_type": "Jinja",
				"pdf_generator": "chrome",
				"html": HTML,
			}
		).insert()
		made.append(NAME)

	frappe.db.set_default(MADE, "1")

	return made
