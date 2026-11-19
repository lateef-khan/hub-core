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
from pydantic import StrictBool, StrictFloat, StrictInt, StrictStr, TypeAdapter, ValidationError

from hub_erp.ask_first.questions import action_questions
from hub_erp.ask_first.types.question import Question
from hub_erp.ask_first.types.question_error import QuestionError

FLAG = "hub_erp_answers"

# The browser's answers, {fieldname: value}. A value is plain: a list or a dict would reach `frappe.db.exists` as a filter.
Answer = StrictStr | StrictInt | StrictFloat | StrictBool | None
ANSWERS = TypeAdapter(dict[str, Answer])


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
	try:
		fields = action_questions(action)
	except QuestionError as error:
		frappe.throw(_("The questions asked before {0} are set up wrong: {1}").format(action, error))

	given = _given(action, answers)
	checked = {}
	for field in fields:
		value = given.get(field.fieldname)
		value = value.strip() if isinstance(value, str) else value
		label = _(field.label or field.fieldname)
		if value in (None, ""):
			if field.reqd:
				frappe.throw(_("Answer {0}.").format(label))
			continue

		if not is_choice(action, field, value):
			frappe.throw(_("{0} is not a choice for {1}.").format(value, label))

		checked[field.fieldname] = value

	return checked


def is_choice(action: str, field: Question, value: Answer) -> bool:
	"""A Select answer is one of its options; a Link answer is a record in its list, under the method's filters."""
	given = frappe.call(field.options_method, action=action) if field.options_method else None
	if field.fieldtype == "Select":
		options = given if given is not None else field.options or ""
		options = options.split("\n") if isinstance(options, str) else options
		return value in {option.get("value") if isinstance(option, dict) else option for option in options}

	if field.fieldtype == "Link":
		return bool(frappe.db.exists(field.options, {**(given or {}), "name": value}))

	return True


def _given(action: str, answers) -> dict[str, Answer]:
	"""The answers as a dict: the browser sends JSON, the server's own callers a dict, and no answers is none."""
	try:
		if isinstance(answers, str):
			return ANSWERS.validate_json(answers)

		return ANSWERS.validate_python(answers or {})
	except ValidationError:
		frappe.throw(_("The answers to the questions asked before {0} could not be read.").format(action))
