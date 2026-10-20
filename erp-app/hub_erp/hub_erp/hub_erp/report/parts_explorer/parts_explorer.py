# License: MIT
"""The Parts Explorer Script Report: the rows and columns of `hub_erp.parts_explorer`, with the stock note and the
messages that tell the user why a grid is empty or cut."""

import frappe
from frappe import _
from frappe.utils import escape_html

from hub_erp.parts_explorer import filters as filter_bar
from hub_erp.parts_explorer import rows
from hub_erp.parts_explorer.columns import report_columns
from hub_erp.parts_explorer.stock import resolve_warehouse


def execute(filters=None):
	extra = filter_bar.extra_filters()
	chosen = filter_bar.parse_filters(filters, extra)
	comparing = bool(chosen.bom and chosen.compare_with)
	header = []
	if comparing:
		compared = rows.build_compare(chosen, extra)
		found, header = compared.rows, compared.header
	else:
		found = rows.build(chosen, extra)
	message = _message(chosen, len(found), header)
	return report_columns(compare=comparing), [row.to_dict() for row in found], message


def _message(chosen, count: int, header: list | None = None) -> str:
	notes = []
	if chosen.compare_with and not chosen.bom:
		notes.append(_("Choose a BOM to compare {0} with.").format(frappe.bold(chosen.compare_with)))
	elif chosen.compare_with and not count:
		notes.append(
			_("No line that passes the filters differs between {0} and {1}.").format(
				frappe.bold(chosen.bom), frappe.bold(chosen.compare_with)
			)
		)
	if header:
		notes.append(_header_changes(chosen, header))
	if chosen.extra and not chosen.bom:
		notes.append(_("Choose a BOM to use the {0} filter.").format(", ".join(chosen.extra)))
	elif not (chosen.bom or chosen.item_group or chosen.search or chosen.compare_with):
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


def _header_changes(chosen, header: list) -> str:
	"""The fields of the BOM itself that differ (quantity, costs, and so on), shut away until the user opens them."""
	meta = frappe.get_meta("BOM")
	title = _("{0} fields of the BOM itself differ").format(len(header))
	lines = "".join(
		f"<tr><td>{escape_html(_(meta.get_label(name)))}</td>"
		f"<td>{escape_html(str(was or ''))}</td><td>{escape_html(str(now or ''))}</td></tr>"
		for name, was, now in header
	)
	head = f"<tr><th></th><th>{escape_html(chosen.compare_with)}</th><th>{escape_html(chosen.bom)}</th></tr>"
	return f"<details><summary>{title}</summary><table class='table table-bordered'>{head}{lines}</table></details>"
