# License: MIT
"""The answers to an action's questions (questions.py), checked on the server and handed to the company code.

The browser is not trusted: an action that has questions runs inside `asking(action, answers)`, which checks every answer
against the declared fields first, and stops the action before it changes anything when one is wrong. While the action runs,
`current_answers(action)` gives the checked answers, so the company's own `doc_events` handler (a Delivery Note's
`before_insert`, say) puts them on the documents the action makes, in the same save.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import frappe
from frappe import _

from hub_erp.ask_first.questions import action_questions

FLAG = "hub_erp_answers"


@contextmanager
def asking(action: str, answers) -> Iterator[dict]:
	"""Checks `answers` (a dict, or the browser's JSON) against the action's questions, and gives the checked answers to
	`current_answers` until the block ends. Only declared questions are kept."""
	checked = checked_answers(action, answers)
	running = frappe.flags.setdefault(FLAG, {})
	running[action] = checked
	try:
		yield checked
	finally:
		running.pop(action, None)


def current_answers(action: str) -> dict | None:
	"""The checked answers of `action` while it runs (empty when it has no questions), or None when it is not running."""
	return (frappe.flags.get(FLAG) or {}).get(action)


def checked_answers(action: str, answers) -> dict:
	given = frappe.parse_json(answers) if isinstance(answers, str) else answers or {}
	checked = {}
	for field in action_questions(action):
		value = given.get(field["fieldname"])
		value = value.strip() if isinstance(value, str) else value
		label = _(field.get("label") or field["fieldname"])
		if value in (None, ""):
			if field.get("reqd"):
				frappe.throw(_("Answer {0}.").format(label))
			continue

		if not is_choice(action, field, value):
			frappe.throw(_("{0} is not a choice for {1}.").format(value, label))

		checked[field["fieldname"]] = value

	return checked


def is_choice(action: str, field: dict, value) -> bool:
	"""A Select answer is one of its options; a Link answer is a record in its list, under the method's filters."""
	given = frappe.call(field["options_method"], action=action) if field.get("options_method") else None
	if field.get("fieldtype") == "Select":
		options = given if given is not None else field.get("options") or ""
		options = options.split("\n") if isinstance(options, str) else options
		return value in {option.get("value") if isinstance(option, dict) else option for option in options}

	if field.get("fieldtype") == "Link":
		return bool(frappe.db.exists(field["options"], {**(given or {}), "name": value}))

	return True
