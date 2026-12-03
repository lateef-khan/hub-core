# License: MIT
"""Turns the framework's monitor on for the site (docs/erp-app/job-events.md).

With `monitor: 1` in the site's config, the framework writes one line per request and per background job run to
`logs/monitor.json.log`. The nightly job (ship.py) ships the job lines and drops the request lines, and the file has a
size cap (monitor_log.py), so the monitor is turned on only together with them.
"""

import frappe
from frappe.installer import update_site_config

KEY = "monitor"


def apply_monitor() -> None:
	"""`after_install` and `after_migrate`: writes `monitor: 1` into the site's config, when it is not there."""
	if frappe.conf.get(KEY) != 1:
		update_site_config(KEY, 1)
