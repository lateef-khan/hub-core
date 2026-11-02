# License: MIT
"""Brings the "Awaiting payment" stage to a site whose ship queue already ran.

A new site gets the tab and the stages from `apply.apply_shipping`; Frappe marks this patch as done at install without
running it. A site that made the other tabs earlier gets the new tab here, and every open order is staged again so an
unpaid one moves out of Ready and Back ordered. A site that never ran the ship queue has no stage field yet, so
`apply_shipping` does all of it after this migrate, and this patch does nothing.
"""

import frappe

from hub_erp.shipping.apply import STAGES_FILLED
from hub_erp.shipping.layouts import LAYOUTS, MADE, make_layout
from hub_erp.shipping.orders import refresh_open_orders

TAB = "Ship queue: Awaiting payment"


def execute():
	if not frappe.db.get_default(MADE):
		return

	make_layout(*next(layout for layout in LAYOUTS if layout[0] == TAB))

	if frappe.db.get_default(STAGES_FILLED):
		refresh_open_orders()
