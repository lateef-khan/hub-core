# License: MIT
"""The Assignment Rule that sends each Needs a Person visit to a dispatcher. Frappe runs its conditions and its description,
so here they run against a small stand-in for what Frappe gives them, and the rule is made on a fake site."""

from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp.service.contractors import dispatcher_rule as module
from hub_erp.service.contractors import offers


@pytest.fixture
def site():
	"""A site where the rule is not made yet. `site.rules` is what `insert` was called with."""
	rules = []
	existing = set()
	defaults = set()

	def get_doc(values):
		return SimpleNamespace(insert=lambda: rules.append(values))

	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_doc.side_effect = get_doc
		frappe.db.exists.side_effect = lambda doctype, name: name in existing
		frappe.db.get_default.side_effect = lambda key: key in defaults
		frappe.db.set_default.side_effect = lambda key, value: defaults.add(key)
		yield SimpleNamespace(rules=rules, existing=existing, defaults=defaults)


def test_the_rule_is_made_the_first_time_turned_off_with_no_dispatcher_in_it(site):
	assert module.apply_dispatcher_rule() == ["Visits that need a person"]

	(rule,) = site.rules
	assert rule["doctype"] == "Assignment Rule"
	assert (rule["document_type"], rule["rule"], rule["disabled"]) == ("Task", "Round Robin", 1)
	assert "users" not in rule


def test_a_second_run_makes_nothing_and_a_rule_a_company_deleted_is_not_made_again(site):
	module.apply_dispatcher_rule()
	site.rules.clear()

	assert module.apply_dispatcher_rule() == []
	assert site.rules == []


def test_a_rule_a_company_already_made_by_that_name_is_left_alone(site):
	site.existing.add("Visits that need a person")

	assert module.apply_dispatcher_rule() == []
	assert site.rules == []


def test_the_rule_may_run_on_every_day_of_the_week(site):
	module.apply_dispatcher_rule()

	(rule,) = site.rules
	# Frappe refuses a rule with no days.
	assert [row["day"] for row in rule["assignment_days"]] == [
		"Monday",
		"Tuesday",
		"Wednesday",
		"Thursday",
		"Friday",
		"Saturday",
		"Sunday",
	]


# What Frappe runs


def holds(condition, assignment_status):
	"""Frappe evaluates a rule's condition with the visit's fields as the names (`frappe.safe_eval(code, None, doc)`)."""
	return bool(eval(condition, {"__builtins__": {}}, {"assignment_status": assignment_status}))


@pytest.mark.parametrize(
	("status", "to_a_dispatcher"),
	[
		("Needs a Person", True),
		("Offered", False),
		("Accepted", False),
		("Booked by a Person", False),
		(None, False),
	],
)
def test_only_a_visit_that_needs_a_person_goes_to_a_dispatcher(site, status, to_a_dispatcher):
	module.apply_dispatcher_rule()

	(rule,) = site.rules
	assert holds(rule["assign_condition"], status) is to_a_dispatcher


@pytest.mark.parametrize(
	("status", "closed"),
	[
		("Needs a Person", False),
		("Offered", True),
		("Accepted", True),
		("Booked by a Person", True),
		(None, True),
	],
)
def test_the_dispatchers_todo_closes_once_the_visit_no_longer_needs_a_person(site, status, closed):
	module.apply_dispatcher_rule()

	(rule,) = site.rules
	assert holds(rule["close_condition"], status) is closed


def test_the_todo_names_the_visit_and_why_it_needs_a_person(site):
	module.apply_dispatcher_rule()

	(rule,) = site.rules
	# Frappe renders the description with the visit's fields as the names.
	text = jinja2.Environment().from_string(rule["description"])
	assert text.render(subject="Fix belt", assignment_note="No contractor is free.") == (
		"Needs a Person: Fix belt. No contractor is free."
	)
	assert text.render(subject="Fix belt", assignment_note=None) == "Needs a Person: Fix belt."


# When Frappe is told
# Frappe runs its Assignment Rules on a document's save events. The visit's Contractor Assignment is written with
# `frappe.db.set_value` and `doc.db_set`, which fire none, so the app runs the rules itself, once the new status is written.


@pytest.fixture
def rules_run():
	"""A site with visit TASK-1. `rules_run` lists the Contractor Assignment the visit had each time Frappe's Assignment Rules
	were run on it, and `status` is the one stored now."""
	status = {"now": None}
	seen = []

	def set_value(doctype, name, values):
		status["now"] = values["assignment_status"]

	def get_doc(doctype, name):
		return SimpleNamespace(name=name, assignment_status=status["now"])

	with (
		mock.patch.object(offers, "frappe") as offers_frappe,
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "assignment_rule") as assignment_rule,
	):
		offers_frappe.db.set_value.side_effect = set_value
		offers_frappe.get_doc.side_effect = get_doc
		assignment_rule.apply.side_effect = lambda doc: seen.append(doc.assignment_status)
		yield SimpleNamespace(seen=seen, frappe=frappe, apply=assignment_rule.apply)


def test_a_visit_that_moves_to_a_new_assignment_has_the_rules_run_with_that_assignment(rules_run):
	offers.set_assignment("TASK-1", "Needs a Person", None)

	assert rules_run.seen == ["Needs a Person"]


def test_a_rule_that_fails_is_logged_and_does_not_undo_the_visits_change(rules_run):
	# A dispatcher rule turned on with no dispatcher in it fails when it picks one.
	rules_run.apply.side_effect = IndexError("list index out of range")

	offers.set_assignment("TASK-1", "Needs a Person", "No contractor is free.")

	rules_run.frappe.log_error.assert_called_once()


class Visit:
	"""A Task in `on_update`, saved with a contractor: it was Needs a Person. `db_set` writes the fields on it, like Frappe's."""

	name = "TASK-1"

	def __init__(self):
		self.fields = {"contractor": "Bay Gym Techs", "status": "Open", "assignment_status": "Needs a Person"}

	def get(self, fieldname):
		return self.fields.get(fieldname)

	@property
	def assignment_status(self):
		return self.fields["assignment_status"]

	def has_value_changed(self, fieldname):
		return False

	def db_set(self, values):
		self.fields.update(values)


def test_a_person_giving_a_needs_a_person_visit_a_contractor_has_the_rules_run_with_the_new_assignment(
	rules_run,
):
	with (
		mock.patch.object(offers, "frappe"),
		mock.patch.object(offers, "withdraw_open"),
		mock.patch.object(offers, "may_start", return_value=False),
	):
		offers.on_task_update(Visit())

	assert rules_run.seen == ["Booked by a Person"]
