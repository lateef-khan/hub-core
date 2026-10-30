# License: MIT
"""The "Pick Sheet" Print Format of a Delivery Note, made once: what to pick for one order, bin by bin, with no prices.

"Print pick sheets" in the ship queue prints the draft Delivery Notes it made in this format, as one PDF. The lines
go in warehouse order, so the picker walks the bins in turn; lines with no warehouse (a service) come last.
After the first run a site default records it, and a format a user edited, renamed or deleted is left as it is.
"""

import frappe

PRINT_FORMAT = "Print Format"
PICK_SHEET = "Pick Sheet"
MADE = "hub_erp_pick_sheet_made"
STYLE = """
.hub-pick-sheet h2 { margin: 0 0 4mm; }
.hub-pick-sheet .head td { padding: 1mm 4mm 1mm 0; }
.hub-pick-sheet table.lines { width: 100%; border-collapse: collapse; margin-top: 4mm; }
.hub-pick-sheet table.lines th, .hub-pick-sheet table.lines td { border-bottom: 1px solid #ccc; padding: 2mm; text-align: left; }
.hub-pick-sheet .qty { text-align: right; }
.hub-pick-sheet .box { width: 10mm; }
"""
# Frappe's print environment does not autoescape, so the template does.
HTML = f"""<style>{STYLE}</style>
<div class="hub-pick-sheet">
	<h2>Pick sheet</h2>
	<table class="head">
		<tr><td>Order</td><td><b>{{{{ doc.items | map(attribute="against_sales_order") | select | unique | join(", ") | e }}}}</b></td></tr>
		<tr><td>Customer</td><td>{{{{ (doc.customer_name or doc.customer or "") | e }}}}</td></tr>
		<tr><td>Delivery Note</td><td>{{{{ doc.name | e }}}}</td></tr>
	</table>
	<table class="lines">
		<thead><tr><th>Warehouse</th><th>Item</th><th>Description</th><th class="qty">Qty</th><th>UOM</th><th class="box">Picked</th></tr></thead>
		<tbody>
		{{% for row in (doc.items | selectattr("warehouse") | sort(attribute="warehouse,item_code") | list) + (doc.items | rejectattr("warehouse") | list) %}}
			<tr>
				<td>{{{{ (row.warehouse or "") | e }}}}</td>
				<td>{{{{ row.item_code | e }}}}</td>
				<td>{{{{ (row.item_name or "") | e }}}}</td>
				<td class="qty">{{{{ row.get_formatted("qty", doc) | e }}}}</td>
				<td>{{{{ (row.uom or "") | e }}}}</td>
				<td class="box">&#9744;</td>
			</tr>
		{{% endfor %}}
		</tbody>
	</table>
</div>
"""


def apply_pick_sheet() -> list[str]:
	"""Runs from `apply.apply_shipping`. Returns the name when it made the format."""
	if frappe.db.get_default(MADE):
		return []
	made = []
	if not frappe.db.exists(PRINT_FORMAT, PICK_SHEET):
		frappe.get_doc(
			{
				"doctype": PRINT_FORMAT,
				"name": PICK_SHEET,
				"doc_type": "Delivery Note",
				"module": "Hub ERP",
				"standard": "No",
				"custom_format": 1,
				"print_format_type": "Jinja",
				"html": HTML,
			}
		).insert()
		made.append(PICK_SHEET)
	frappe.db.set_default(MADE, "1")
	return made
