# License: MIT
"""Frappe's own Map view for a DocType whose place is a Link to an Address, with no patch of Frappe.

Frappe's Map view draws a DocType that has a `location` field or `latitude` and `longitude` fields. A visit (Task) has
neither: its place is its Service Address, which has the point (geocoding/). Each row of Map Settings (a DocType, its
Address field and its Label field) gets a List Client Script, "Hub Core Map: <DocType>". Frappe runs a Client Script after
the DocType's own list scripts, so it can turn the Map entry on and draw the pins itself: it calls the shared
`hub_erp.maps.address_map_view` (public/js/address_map_view.js), which reads the points of the records on the page from
`get_points`.
"""

import json

import frappe
from frappe import _

SETTINGS = "Map Settings"
ROWS = "map_doctypes"
ADDRESS = "Address"
CLIENT_SCRIPT = "Client Script"
SCRIPT_PREFIX = "Hub Core Map: "
# Frappe's largest list page.
MAX_NAMES = 2500


@frappe.whitelist()
def get_points(doctype: str, names: list[str] | str) -> list[dict]:
	"""The point and label of each record of `names` the user can read whose Address has a point."""
	row = configured_row(doctype)
	names = list(frappe.parse_json(names) if isinstance(names, str) else names)[:MAX_NAMES]
	if not names:
		return []

	label_field = row.label_field or "name"
	records = frappe.get_list(
		doctype,
		filters={"name": ["in", names]},
		fields=list(dict.fromkeys(["name", row.address_field, label_field])),
		limit_page_length=len(names),
	)
	linked = sorted({record.get(row.address_field) for record in records} - {None, ""})
	if not linked:
		return []

	places = {
		address.name: address
		for address in frappe.get_all(
			ADDRESS, filters={"name": ["in", linked]}, fields=["name", "latitude", "longitude"]
		)
	}

	points = []
	for record in records:
		address = places.get(record.get(row.address_field))
		# Frappe's Map view leaves out a point at 0, 0 too: it is an Address with no point.
		if not address or not (address.latitude or address.longitude):
			continue

		points.append(
			{
				"name": record.name,
				"label": record.get(label_field) or record.name,
				"latitude": address.latitude,
				"longitude": address.longitude,
			}
		)

	return points


def configured_row(doctype: str):
	for row in map_rows():
		if row.document_type == doctype:
			return row

	frappe.throw(_("{0} is not in Map Settings.").format(doctype))


def map_rows() -> list:
	return list(frappe.get_cached_doc(SETTINGS).get(ROWS) or [])


def check_row(row) -> None:
	"""A row's Address field must be a Link to Address on its DocType, and its Label field a field of it."""
	meta = frappe.get_meta(row.document_type)
	address = meta.get_field(row.address_field)
	if not address or address.fieldtype != "Link" or address.options != ADDRESS:
		frappe.throw(
			_("{0} has no field {1} that links to an Address.").format(row.document_type, row.address_field)
		)

	if row.label_field and not meta.get_field(row.label_field):
		frappe.throw(_("{0} has no field {1}.").format(row.document_type, row.label_field))


def sync_client_scripts(rows: list) -> None:
	"""One enabled List Client Script for each row, and none for a DocType that left the table."""
	wanted = {f"{SCRIPT_PREFIX}{row.document_type}": row.document_type for row in rows}
	for name, doctype in wanted.items():
		script = script_text(doctype)
		if frappe.db.exists(CLIENT_SCRIPT, name):
			doc = frappe.get_doc(CLIENT_SCRIPT, name)
			doc.script = script
			doc.enabled = 1
			doc.save(ignore_permissions=True)
			continue

		frappe.get_doc(
			{
				"doctype": CLIENT_SCRIPT,
				"name": name,
				"__newname": name,
				"dt": doctype,
				"view": "List",
				"enabled": 1,
				"script": script,
			}
		).insert(ignore_permissions=True)

	for name in frappe.get_all(CLIENT_SCRIPT, filters={"name": ["like", f"{SCRIPT_PREFIX}%"]}, pluck="name"):
		if name not in wanted:
			frappe.delete_doc(CLIENT_SCRIPT, name, ignore_permissions=True)


def script_text(doctype: str) -> str:
	return (
		"// Made by Map Settings (hub_erp/maps/map_view.py). A change here is replaced on the next save of Map Settings.\n"
		f"hub_erp.maps.address_map_view({json.dumps(doctype)});\n"
	)


def seed_row(doctype: str, address_field: str, label_field: str) -> list[str]:
	"""Adds the row of a module's DocType to Map Settings when it has none. Returns what it added."""
	settings = frappe.get_single(SETTINGS)
	if any(row.document_type == doctype for row in settings.get(ROWS) or []):
		return []

	settings.append(
		ROWS, {"document_type": doctype, "address_field": address_field, "label_field": label_field}
	)
	settings.save(ignore_permissions=True)

	return [f"{doctype} on the map"]
