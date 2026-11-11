# License: MIT
"""Sets up the ship queue on every install and migrate of a site with ERPNext (`hooks.py`).

It makes the custom fields (`custom_fields.py`) on every run, and once each: the default fulfillment point "Ship
queue", whose tabs are the queue's tabs (`fulfillment_points.py`, `layouts.py`), the Pick List print format with the list's name as a barcode (`pick_list_format.py`), and the
stage of the orders that were open before the fields existed. A second run saves nothing.
"""

import frappe

from hub_erp.shipping.custom_fields import apply_custom_fields
from hub_erp.shipping.fulfillment_points import apply_ship_queue_point
from hub_erp.shipping.orders import refresh_open_orders
from hub_erp.shipping.pick_list_format import apply_pick_list_format

ERPNEXT_APP = "erpnext"
STAGES_FILLED = "hub_erp_ship_stages_filled"


def apply_shipping() -> list[str]:
	"""The `after_install` and `after_migrate` hook of hub_erp. Returns what it made, or an empty list."""
	if ERPNEXT_APP not in frappe.get_installed_apps():
		return []
	apply_custom_fields()
	made = apply_ship_queue_point() + apply_pick_list_format()
	if not frappe.db.get_default(STAGES_FILLED):
		refresh_open_orders()
		frappe.db.set_default(STAGES_FILLED, "1")
		made.append("ship_stage of open Sales Orders")
	return made
