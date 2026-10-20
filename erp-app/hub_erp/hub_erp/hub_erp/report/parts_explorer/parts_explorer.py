# License: MIT
"""The Parts Explorer Script Report: the rows and columns of `hub_erp.parts_explorer`, with the stock note and the
messages that tell the user why a grid is empty or cut."""

import frappe
from frappe import _

from hub_erp.parts_explorer import filters as filter_bar
from hub_erp.parts_explorer import rows, settings
from hub_erp.parts_explorer.columns import report_columns
from hub_erp.parts_explorer.stock import resolve_warehouse


def execute(filters=None):
	extra = filter_bar.extra_filters()
	chosen = filter_bar.parse_filters(filters, extra)
	found = rows.build(chosen, extra)
	return report_columns(), [row.to_dict() for row in found], _message(chosen, len(found))


def _message(chosen, count: int) -> str:
	notes = []
	if chosen.extra and not chosen.bom:
		notes.append(_("Choose a BOM to use the {0} filter.").format(", ".join(chosen.extra)))
	elif not (chosen.bom or chosen.item_group or chosen.search):
		notes.append(_("Choose a BOM, an Item Group or type a Search to list parts."))
	elif not chosen.bom and count >= (limit := settings.max_rows_per_call()):
		notes.append(_("Showing the first {0} items. Narrow the filters to see the others.").format(limit))
	warehouse = resolve_warehouse(chosen.warehouse)
	notes.append(
		_("Stock is counted in {0} and the warehouses under it.").format(frappe.bold(warehouse.name))
		if warehouse
		else _("Stock is counted in every warehouse.")
	)
	return "<br>".join(notes)
