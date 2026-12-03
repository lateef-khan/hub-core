# License: MIT
"""Turns the framework's monitor on for the site (docs/erp-app/job-events.md).

With `monitor: 1` in the site's config, the framework writes one line per request and per background job run to
`logs/monitor.json.log`. The monitor is turned on only together with the jobs that rotate that file, ship its job
lines and delete the closed files (monitor_log.py, ship.py), because its request lines hold the visitor's IP address.
"""

import frappe
from frappe.installer import update_site_config

KEY = "monitor"


def apply_monitor() -> None:
	"""`after_install` and `after_migrate`: writes `monitor: 1` into the site's config, when it is not there."""
	if frappe.conf.get(KEY) != 1:
		update_site_config(KEY, 1)
