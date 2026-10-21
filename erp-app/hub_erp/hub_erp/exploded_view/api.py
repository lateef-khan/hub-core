# License: MIT
"""The calls a page that shows an Exploded View makes."""

import frappe

from hub_erp.exploded_view import view


@frappe.whitelist()
def get_view(name: str) -> dict:
	"""The Exploded View `name` with its hotspots joined to the lines of its BOM (see `view.read_view`). It is for
	signed-in staff: it needs the right to read the view and its BOM, and it also sends a view that is not
	published."""
	return view.read_view(name)
