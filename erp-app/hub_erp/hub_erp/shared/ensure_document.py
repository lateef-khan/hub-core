# License: MIT
"""Makes a document, or fixes the fields of one that is there. A second run saves nothing."""

from collections.abc import Mapping
from typing import Any

import frappe

CREATED = "created"
UPDATED = "updated"


def ensure_document(doctype: str, name: str, values: Mapping[str, Any]) -> str | None:
	"""Makes `doctype` `name` with `values`, or saves only the fields that differ.

	Returns `CREATED`, `UPDATED`, or None when the document already had every value.
	"""
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert()
		return CREATED
	current = frappe.db.get_value(doctype, name, list(values), as_dict=True)
	changed = {field: value for field, value in values.items() if not same_value(current.get(field), value)}
	if not changed:
		return None
	document = frappe.get_doc(doctype, name)
	document.update(changed)
	document.save()
	return UPDATED


def same_value(stored: Any, wanted: Any) -> bool:
	"""True when a value read from the database is the one we want. None, "" and 0 are all "not set"."""
	if stored in (None, "", 0) and wanted in (None, "", 0, False):
		return True
	if isinstance(wanted, bool) or isinstance(stored, bool):
		return bool(stored) == bool(wanted)
	if isinstance(wanted, int | float) and isinstance(stored, int | float):
		return abs(float(stored) - float(wanted)) < 1e-6
	return str(stored) == str(wanted)
