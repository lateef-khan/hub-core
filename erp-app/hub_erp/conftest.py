# License: MIT
"""Lets the tests run with pytest alone, with no bench and no site.

Frappe is not installed where the tests run. When it is not importable, put a mock in its place
for every module the app imports. The tests then patch what they need on the module under test.
"""

import importlib.util
import sys
from unittest.mock import MagicMock

FRAPPE_MODULES = (
	"erpnext",
	"erpnext.stock",
	"erpnext.stock.doctype.serial_no",
	"erpnext.stock.doctype.serial_no.serial_no",
	"erpnext.stock.get_item_details",
	"erpnext.stock.reorder_item",
	"erpnext.stock.serial_batch_bundle",
	"erpnext.stock.utils",
	"erpnext.stock.doctype",
	"erpnext.stock.doctype.material_request",
	"erpnext.stock.doctype.material_request.material_request",
	"frappe",
	"frappe.apps",
	"frappe.core",
	"frappe.core.doctype",
	"frappe.core.doctype.communication",
	"frappe.core.doctype.communication.email",
	"frappe.custom",
	"frappe.custom.doctype",
	"frappe.custom.doctype.custom_field",
	"frappe.custom.doctype.custom_field.custom_field",
	"frappe.email",
	"frappe.email.doctype",
	"frappe.email.doctype.email_template",
	"frappe.email.doctype.email_template.email_template",
	"frappe.installer",
	"frappe.permissions",
	"frappe.utils",
	"frappe.utils.file_manager",
	"frappe.utils.modules",
	"frappe.utils.password",
	"frappe.desk",
	"frappe.desk.reportview",
	"frappe.desk.page",
	"frappe.desk.page.setup_wizard",
	"frappe.desk.page.setup_wizard.setup_wizard",
)


def _frappe_is_installed() -> bool:
	try:
		return importlib.util.find_spec("frappe") is not None
	except ImportError:
		return False


if not _frappe_is_installed():
	for _name in FRAPPE_MODULES:
		sys.modules[_name] = MagicMock(name=_name)
	# `@frappe.whitelist(...)` must hand back the function, not a mock, so a test can call it.
	sys.modules["frappe"].whitelist = lambda *_args, **_kwargs: lambda fn: fn
	sys.modules["frappe"].validate_and_sanitize_search_inputs = lambda fn: fn
