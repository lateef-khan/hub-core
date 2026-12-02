# License: MIT
"""Reads the company's values from the `hub_erp_*` keys of the installed apps' `hooks.py`.

The framework gathers a hook key from every installed app, in install order, into one list
(`frappe.get_hooks`). The company app installs after hub_erp (`required_apps = ["hub_erp"]`), so
for a single value the last app's wins. A list key is the values of every app together.

A dict key is gathered field by field: the framework makes each field a list of every app's values for it,
in install order. So `{"currency": "USD"}` reads back as `{"currency": ["USD"]}`.
"""

from collections.abc import Callable
from typing import Any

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


def hook_flag(key: str) -> bool:
	"""True when the last installed app that sets `key` sets it to a true value. False when no app sets it."""
	values = frappe.get_hooks(key)
	return bool(values[-1]) if values else False


def hook_functions(key: str) -> list[Callable]:
	"""The functions every app names under `key`, as dotted paths: in install order, then in each app's
	own order, each once. Empty when no app sets it."""
	return [frappe.get_attr(path) for path in dict.fromkeys(path for path in frappe.get_hooks(key) if path)]


def hook_settings(key: str) -> dict[str, Any]:
	"""A dict key whose fields hold one value each: every field, with the last installed app's value.
	Empty when no app sets it."""
	return {field: values[-1] for field, values in _gathered_dict(key).items() if values}


def hook_map(key: str) -> dict[str, list[str]]:
	"""A dict key whose fields hold lists: every field, with the values of every app together, sorted,
	each once. Empty when no app sets it."""
	return {field: sorted(set(values)) for field, values in _gathered_dict(key).items()}


def _gathered_dict(key: str) -> dict[str, list]:
	gathered = frappe.get_hooks(key)
	return gathered if isinstance(gathered, dict) else {}
