# License: MIT
"""The questions a person answers before a Hub Core action runs (docs/erp-app/company-hooks.md, "Ask first").

A company app sets `hub_erp_ask_first` in its hooks.py: each action's name, and the Frappe dialog fields to ask. Frappe
gathers a dict key field by field, so each action holds the fields of every app together, in install order. The Desk's boot
carries them (`extend_bootinfo`), and the shared front-end helper (`public/js/data/ask_first.js`) asks them.
"""

import frappe

HOOK = "hub_erp_ask_first"
BOOT_KEY = "hub_erp_ask_first"


def questions() -> dict[str, list[dict]]:
	"""Each action's questions. A later app's question with the same `fieldname` replaces the earlier one in place."""
	gathered = frappe.get_hooks(HOOK)
	if not isinstance(gathered, dict):
		return {}

	merged = {}
	for action, fields in gathered.items():
		by_name = {}
		for field in fields:
			by_name[field["fieldname"]] = field

		merged[action] = list(by_name.values())

	return merged


def action_questions(action: str) -> list[dict]:
	return questions().get(action, [])


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: adds `hub_erp_ask_first`, the questions of each action."""
	bootinfo[BOOT_KEY] = questions()
