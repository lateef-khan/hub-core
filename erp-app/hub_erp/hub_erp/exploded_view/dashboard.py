# License: MIT
"""The Item form's "Connections" list shows an Item's Exploded Views."""

from frappe import _

EXPLODED_VIEW = "Exploded View"


def extend_item_dashboard(data: dict) -> dict:
	"""The `override_doctype_dashboards` hook of Item: adds the Exploded View, found by its `item` field, as a
	group of its own after the ERP's."""
	data.setdefault("non_standard_fieldnames", {})[EXPLODED_VIEW] = "item"
	data.setdefault("transactions", []).append({"label": _("Drawings"), "items": [EXPLODED_VIEW]})
	return data
