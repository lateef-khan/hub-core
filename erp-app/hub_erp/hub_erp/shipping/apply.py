# License: MIT
"""Sets up the ship queue on every install and migrate of a site with ERPNext (`hooks.py`).

It makes the custom fields (`custom_fields.py`) on every run, and once each: the "Pick Sheet" Print Format
(`pick_sheet.py`), the list layouts that are the queue's tabs (`layouts.py`), and the stage of the orders that were
open before the fields existed. A second run saves nothing.
"""

import frappe

from hub_erp.shipping.custom_fields import apply_custom_fields
from hub_erp.shipping.layouts import apply_layouts
from hub_erp.shipping.orders import refresh_open_orders
from hub_erp.shipping.pick_sheet import apply_pick_sheet

ERPNEXT_APP = "erpnext"
STAGES_FILLED = "hub_erp_ship_stages_filled"


def apply_shipping() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns what it made, or an empty list."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	apply_custom_fields()
	made = apply_pick_sheet() + apply_layouts()
	if not frappe.db.get_default(STAGES_FILLED):
		refresh_open_orders()
		frappe.db.set_default(STAGES_FILLED, "1")
		made.append("ship_stage of open Sales Orders")
	return made
