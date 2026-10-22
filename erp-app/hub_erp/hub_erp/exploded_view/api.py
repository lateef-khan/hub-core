# License: MIT
"""The calls a page that shows an Exploded View makes."""

import frappe
from frappe.utils import getdate, nowdate

from hub_erp.exploded_view import parts, view


@frappe.whitelist()
def get_view(name: str) -> dict:
	"""The Exploded View `name` with its hotspots joined to the lines of its BOM (see `view.read_view`). It is for
	signed-in staff: it needs the right to read the view and its BOM."""
	return view.read_view(name)


@frappe.whitelist()
def get_part_info(item_codes: str | list) -> dict:
	"""The price and stock the viewer's panel shows for each part (see `parts.read_part_info`). `item_codes` is a list
	of Item codes, or its JSON text. It needs the right to read Items."""
	return parts.read_part_info(frappe.parse_json(item_codes), getdate(nowdate()))


@frappe.whitelist()
def drawings_for_part(item_code: str) -> list[dict]:
	"""The drawings that show the part, with the callout numbers it has on each (see `parts.drawings_for_part`)."""
	return parts.drawings_for_part(item_code)


@frappe.whitelist()
def drawings_for_bom(bom: str) -> list[dict]:
	"""The drawings whose callouts name the lines of the BOM (see `parts.drawings_for_bom`)."""
	return parts.drawings_for_bom(bom)
