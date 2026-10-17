# License: MIT
"""Reads the company's values from the `hub_erp_*` keys of the installed apps' `hooks.py`.

Frappe gathers a hook key from every installed app, in install order, into one list
(`frappe.get_hooks`). The company app installs after hub_erp (`required_apps = ["hub_erp"]`), so
for a single value the last app's wins. A list key is the values of every app together.
"""

import frappe

from hub_erp.shared.types.setup_error import SetupError


def hook_value(key: str) -> str:
	"""The one value of `key`: the last installed app's. Stops when no app sets it."""
	values = [value for value in frappe.get_hooks(key) if value]
	if not values:
		raise SetupError(f"Set {key} in the company app's hooks.py.")
	return values[-1]


def hook_list(key: str) -> list[str]:
	"""Every value of `key` from every app, sorted, each once. Stops when no app sets it."""
	values = sorted({value for value in frappe.get_hooks(key) if value})
	if not values:
		raise SetupError(f"Set {key} in the company app's hooks.py.")
	return values
