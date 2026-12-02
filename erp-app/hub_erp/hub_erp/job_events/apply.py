# License: MIT
"""Turns the framework's monitor on for the site (`monitor: 1` in its site_config.json), on install and on every
migrate, so every company gets it on its next update (docs/erp-app/job-events.md)."""

import frappe
from frappe.installer import update_site_config

MONITOR = "monitor"


def apply_monitor() -> None:
	if not frappe.conf.get(MONITOR):
		update_site_config(MONITOR, 1)
