# License: MIT
"""Keeps the framework's onboarding off.

Onboarding is the step boxes on a module's page ("Keep track of your stock: 0 of 5 steps done") and
the form tours. The setup wizard turns it on when it finishes, so setup turns it off again, on the
first run and on every run after.
"""

import frappe


def turn_off_onboarding() -> bool:
	"""Returns True when it turned onboarding off, False when it was off already."""
	if not frappe.db.get_single_value("System Settings", "enable_onboarding"):
		return False
	frappe.db.set_single_value("System Settings", "enable_onboarding", 0)
	return True
