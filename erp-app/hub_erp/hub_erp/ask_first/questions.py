# License: MIT
"""The questions a person answers before a Hub Core action runs (docs/erp-app/company-hooks.md, "Ask first").

A company app sets `hub_erp_ask_first` in its hooks.py: each action's name, and the framework dialog fields to ask. The framework
gathers a dict key field by field, so each action holds the fields of every app together, in install order. The Desk's boot
carries them (`extend_bootinfo`), and the shared front-end helper (`public/js/data/ask_first.js`) asks them.
"""

import frappe
from pydantic import ValidationError

from hub_erp.ask_first.types.question import Question
from hub_erp.ask_first.types.question_error import QuestionError

HOOK = "hub_erp_ask_first"
BOOT_KEY = "hub_erp_ask_first"


def questions() -> dict[str, list[Question]]:
	"""Each action's questions. A later app's question with the same `fieldname` replaces the earlier one in place.
	Raises `QuestionError` when a question is not one Hub Core can ask and check."""
	gathered = frappe.get_hooks(HOOK)
	if not isinstance(gathered, dict):
		return {}

	merged = {}
	for action, fields in gathered.items():
		by_name = {}
		for number, field in enumerate(fields, start=1):
			question = _question(action, number, field)
			by_name[question.fieldname] = question

		merged[action] = list(by_name.values())

	return merged


def action_questions(action: str) -> list[Question]:
	return questions().get(action, [])


def extend_boot(bootinfo) -> None:
	"""`extend_bootinfo` hook: adds `hub_erp_ask_first`, the questions of each action, as the company app wrote them.
	A wrong question leaves every question out and goes to the Error Log: the Desk still opens, and the action stops on
	the server (answers.py) rather than run unchecked."""
	try:
		asked = questions()
	except QuestionError as error:
		frappe.log_error(title="hub_erp_ask_first", message=str(error))
		asked = {}

	bootinfo[BOOT_KEY] = {
		action: [question.model_dump(exclude_unset=True) for question in fields]
		for action, fields in asked.items()
	}


def _question(action: str, number: int, field) -> Question:
	try:
		return Question.model_validate(field)
	except ValidationError as error:
		problems = "; ".join(
			f"{'.'.join(str(part) for part in problem['loc']) or 'question'}: {problem['msg']}"
			for problem in error.errors()
		)
		raise QuestionError(f"{HOOK}[{action!r}], question {number}: {problems}") from error
