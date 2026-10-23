# License: MIT
"""One Exploded View as the viewer reads it: the drawing, its hotspots, and the BOM lines each hotspot names."""

import json

import frappe
from erpnext.stock.get_item_details import get_default_bom
from frappe import _

from hub_erp.exploded_view import orientation, rule, settings

EXPLODED_VIEW = "Exploded View"
BOM = "BOM"
VIEW_FIELDS = (
	"name",
	"title",
	"item",
	"drawing",
	"page_width",
	"page_height",
)
HOTSPOT_FIELDS = ("name", "callout_number", "x", "y", "w", "h")


def read_view(name: str) -> dict:
	"""The view `name` as a dict: its fields, `turn` (the degrees clockwise the viewer turns the page to stand it upright:
	the turn a person chose, else the one the import found), `bom` (the one it names, else the Item's default BOM, blank when it
	has none), `callout_field` (the setting), and `hotspots` in order, each with its `anchors` as data and its
	`lines`, the BOM lines that carry its number (see `rule.join`), and `callouts`, every callout number of the BOM
	with its lines (the hotspot editor tells a number the BOM has from one it lacks, and lists the BOM numbers no
	hotspot has). Throws unless the user may read the view and its BOM."""
	view = frappe.get_doc(EXPLODED_VIEW, name)
	view.check_permission("read")
	return join_view(view)


def join_view(view, check: bool = True) -> dict:
	"""The answer of `read_view` for the record `view`. With `check` false the BOM is read with no permission test: the
	shop's guest call (`shop.py`) has already decided the view may be shown."""
	bom = view.bom or get_default_bom(view.item) or ""
	field = settings.callout_field()
	lines = read_lines(bom, field, check) if bom and field else []
	groups = rule.lines_by_callout(lines, field) if field else {}
	hotspots = [
		{**{key: row.get(key) for key in HOTSPOT_FIELDS}, "anchors": _anchors(row.anchors)}
		for row in view.hotspots
	]
	return {
		**{key: view.get(key) for key in VIEW_FIELDS},
		"turn": orientation.effective(view.get("turn"), view.get("import_turn")),
		"bom": bom,
		"callout_field": field,
		"hotspots": rule.attach(hotspots, groups),
		"callouts": groups,
	}


def read_lines(bom: str, field: str, check: bool = True) -> list[dict]:
	"""The lines of `bom`, with the callout number's field. Throws if the user may not read the BOM (unless `check` is
	false), or the setting names a field BOM Item no longer has."""
	if check:
		frappe.has_permission(BOM, "read", doc=bom, throw=True)
	if not frappe.get_meta(settings.BOM_ITEM).has_field(field):
		frappe.throw(
			_("Exploded View Settings names the field {0}, which BOM Item does not have.").format(field)
		)
	return frappe.get_all(
		settings.BOM_ITEM,
		filters={"parent": bom, "parenttype": BOM},
		fields=sorted({*rule.LINE_FIELDS, field}),
		order_by="idx asc",
		parent_doctype=BOM,
	)


def _anchors(value):
	"""The anchors as data: a JSON field arrives as text from a form and as data from the database."""
	if isinstance(value, str):
		return json.loads(value) if value.strip() else None
	return value
