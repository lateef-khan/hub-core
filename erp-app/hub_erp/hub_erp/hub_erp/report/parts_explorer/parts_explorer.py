# License: MIT
"""The Parts Explorer Script Report: the rows and columns of `hub_erp.parts_explorer`, with the stock note and the
messages that tell the user why a grid is empty or cut.

The report page runs it with the rows on demand: a "Loading..." row stands under each node, and the page loads
what is under a node with `get_children` when the user opens it (public/js/parts_picker.bundle.js). Every other
run is complete: an export, an Auto Email, and a run in the background have no page to open a node."""

import frappe
from frappe import _

from hub_erp.parts_explorer import filters as filter_bar
from hub_erp.parts_explorer import rows
from hub_erp.parts_explorer.columns import report_columns
from hub_erp.parts_explorer.stock import resolve_warehouse

RUN = "frappe.desk.query_report.run"


def execute(filters=None):
	extra = filter_bar.extra_filters()
	chosen = filter_bar.parse_filters(filters, extra)
	found = rows.build(chosen, extra, on_demand=frappe.form_dict.get("cmd") == RUN)
	return report_columns(), [row.to_dict() for row in found], _message(chosen, len(found))


def _message(chosen, count: int) -> str:
	notes = []
	if chosen.extra and not chosen.bom:
		notes.append(_("Choose a BOM to use the {0} filter.").format(", ".join(chosen.extra)))
	elif not (chosen.bom or chosen.item_group or chosen.search):
		notes.append(_("Choose a BOM, an Item Group or type a Search to list parts."))
	elif not chosen.bom and count >= rows.ROW_LIMIT:
		notes.append(
			_("Showing the first {0} items. Narrow the filters to see the others.").format(rows.ROW_LIMIT)
		)
	warehouse = resolve_warehouse(chosen.warehouse)
	notes.append(
		_("Stock is counted in {0} and the warehouses under it.").format(frappe.bold(warehouse.name))
		if warehouse
		else _("Stock is counted in every warehouse.")
	)
	return "<br>".join(notes)
