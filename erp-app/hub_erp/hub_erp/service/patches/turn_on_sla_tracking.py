# License: MIT
"""Turns on SLA tracking once on a site that already had the service side before it came with intake.

`settings.apply_defaults` turns it on at install, where Frappe marks this patch as done without running it.
A site that already saved "Warranty Starts On" gets it here; Frappe's Patch Log keeps it from running again.
"""

import frappe

from hub_erp.service.settings import SUPPORT_SETTINGS, TRACK_SLA


def execute():
	frappe.db.set_single_value(SUPPORT_SETTINGS, TRACK_SLA, 1)
