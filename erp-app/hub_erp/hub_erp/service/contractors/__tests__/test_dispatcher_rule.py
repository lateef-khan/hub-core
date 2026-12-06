# License: MIT
"""The Assignment Rule that sends each Needs a Person visit to a dispatcher. The rule is made on a fake site, and the
dispatcher's ToDo is kept in a small stand-in for the site's ToDos. The framework's own `do_assignment` is a stand-in too."""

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
	# The framework refuses a rule with no days.
	assert [row["day"] for row in rule["assignment_days"]] == [
		"Monday",
		"Tuesday",
		"Wednesday",
		"Thursday",
		"Friday",
		"Saturday",
		"Sunday",
	]


# What the framework runs
# The framework never runs this rule on a save: it is kept turned off (`refuse_enabling` stops anyone turning it on), because a rule
# that is on closes or reopens every ToDo of a Task, not only its own. Only the text of the dispatcher's ToDo is the framework's.


def test_the_todo_names_the_visit_and_why_it_needs_a_person(site):
	module.apply_dispatcher_rule()

	(rule,) = site.rules
	# The framework renders the description with the visit's fields as the names.
	text = jinja2.Environment().from_string(rule["description"])
	assert text.render(subject="Fix belt", assignment_note="No contractor is free.") == (
		"Needs a Person: Fix belt. No contractor is free."
	)
	assert text.render(subject="Fix belt", assignment_note=None) == "Needs a Person: Fix belt."


# What the app does
# The framework's own save-time run is off, so the app hands a visit to the rule itself, when the visit needs a person, and closes
# the rule's ToDo when the visit does not any more.

DISPATCHER = "dispatch@example.com"
TECHNICIAN = "tech@example.com"


class FakeTodo:
	"""A ToDo as the test site keeps it. `save` writes it back."""

	def __init__(self, store, name):
		self.store = store
		self.name = name
		self.status = store[name]["status"]

	def save(self, ignore_permissions=False):
		self.store[self.name]["status"] = self.status


@pytest.fixture
def desk():
	"""A site where visit TASK-1 and project Task TASK-2 exist, and the dispatcher rule is made with one dispatcher.
	`desk.todos` is each ToDo's fields by name; `desk.assign` is the framework's `do_assignment` for the rule, which adds the
	dispatcher's ToDo; `desk.rule.users` is the rule's dispatchers; `desk.visit.assignment_status` is the visit's."""
	todos = {}
	visit = SimpleNamespace(name="TASK-1", assignment_status=None)
	visit.as_dict = lambda: {"name": visit.name, "assignment_status": visit.assignment_status}
	tasks = {"TASK-1": visit, "TASK-2": SimpleNamespace(name="TASK-2", assignment_status=None)}
	tasks["TASK-2"].as_dict = lambda: {"name": "TASK-2", "assignment_status": None}
	made = {"rule": True}

	def assign(doc):
		todos[f"TODO-{len(todos) + 1}"] = {
			"reference_type": "Task",
			"reference_name": doc["name"],
			"allocated_to": DISPATCHER,
			"assignment_rule": module.RULE_NAME,
			"status": "Open",
		}
		return True

	rule = SimpleNamespace(
		name=module.RULE_NAME,
		users=[SimpleNamespace(user=DISPATCHER)],
		do_assignment=mock.Mock(side_effect=assign),
	)

	def get_doc(doctype, name):
		if doctype == "Task":
			return tasks[name]
		if doctype == module.RULE:
			return rule
		return FakeTodo(todos, name)

	def get_all(doctype, filters, pluck):
		assert doctype == "ToDo"
		return [
			name
			for name, todo in todos.items()
			if all(todo.get(key) == value for key, value in filters.items())
		]

	def set_value(doctype, name, values):
		for field, value in values.items():
			setattr(tasks[name], field, value)

	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(offers, "frappe") as offers_frappe:
		frappe.get_doc.side_effect = get_doc
		frappe.get_all.side_effect = get_all
		frappe.db.exists.side_effect = lambda doctype, name: made["rule"]
		offers_frappe.get_doc.side_effect = get_doc
		offers_frappe.db.set_value.side_effect = set_value

		def todo(task, user, status, rule_name=None):
			todos[f"TODO-{len(todos) + 1}"] = {
				"reference_type": "Task",
				"reference_name": task,
				"allocated_to": user,
				"assignment_rule": rule_name,
				"status": status,
			}

		yield SimpleNamespace(
			todos=todos,
			visit=visit,
			tasks=tasks,
			rule=rule,
			frappe=frappe,
			no_rule=lambda: made.update(rule=False),
			todo=todo,
			statuses=lambda: {(t["reference_name"], t["allocated_to"]): t["status"] for t in todos.values()},
		)


def test_a_save_of_a_visit_leaves_its_technicians_open_todo_open(desk):
	desk.todo("TASK-1", TECHNICIAN, "Open")

	module.close_dispatcher_todos(desk.tasks["TASK-1"])

	assert desk.statuses() == {("TASK-1", TECHNICIAN): "Open"}


def test_a_save_of_a_project_task_leaves_its_closed_todo_closed(desk):
	desk.todo("TASK-2", TECHNICIAN, "Closed")

	module.close_dispatcher_todos(desk.tasks["TASK-2"])

	assert desk.statuses() == {("TASK-2", TECHNICIAN): "Closed"}


def test_a_visit_set_to_needs_a_person_gets_a_dispatcher_todo(desk):
	offers.set_assignment("TASK-1", "Needs a Person", "No contractor is free.")

	assert desk.statuses() == {("TASK-1", DISPATCHER): "Open"}
	desk.rule.do_assignment.assert_called_once_with({"name": "TASK-1", "assignment_status": "Needs a Person"})


def test_a_visit_that_leaves_needs_a_person_has_only_the_dispatchers_todo_closed(desk):
	desk.todo("TASK-1", TECHNICIAN, "Open")
	desk.todo("TASK-2", DISPATCHER, "Open", module.RULE_NAME)
	offers.set_assignment("TASK-1", "Needs a Person", None)

	offers.set_assignment("TASK-1", "Booked by a Person", None)

	assert desk.statuses() == {
		("TASK-1", TECHNICIAN): "Open",
		("TASK-1", DISPATCHER): "Closed",
		("TASK-2", DISPATCHER): "Open",
	}


def test_a_visit_goes_to_a_dispatcher_only_when_the_rule_has_one(desk):
	desk.rule.users = []

	offers.set_assignment("TASK-1", "Needs a Person", None)

	assert desk.statuses() == {}


def test_a_site_without_the_rule_hands_nothing_over_and_closes_nothing(desk):
	desk.no_rule()
	desk.todo("TASK-1", TECHNICIAN, "Open")

	offers.set_assignment("TASK-1", "Needs a Person", None)
	offers.set_assignment("TASK-1", "Booked by a Person", None)

	assert desk.statuses() == {("TASK-1", TECHNICIAN): "Open"}


def test_a_rule_that_fails_is_logged_and_does_not_undo_the_visits_change(desk):
	desk.rule.do_assignment.side_effect = IndexError("list index out of range")

	offers.set_assignment("TASK-1", "Needs a Person", "No contractor is free.")

	desk.frappe.log_error.assert_called_once()
	assert desk.visit.assignment_status == "Needs a Person"


def saved_visit(**fields):
	"""The visit TASK-1 as the Task `on_update` hook gets it, with no change to its contractor."""
	values = {"name": "TASK-1", "contractor": None, "status": "Open", "warranty_claim": "WC-1", **fields}

	return SimpleNamespace(
		name="TASK-1",
		get=values.get,
		db_set=values.update,
		has_value_changed=lambda field: False,
		flags=SimpleNamespace(in_insert=False),
	)


@pytest.fixture
def on_update(desk):
	"""Runs the Task `on_update` hook of the app on a saved visit."""
	with (
		mock.patch.object(offers, "withdraw_open"),
		mock.patch.object(offers, "purchase_order"),
		mock.patch.object(offers, "_", side_effect=lambda text: text),
	):
		yield lambda visit: offers.on_task_update(visit)


def test_a_person_booking_a_visit_from_the_needs_a_person_list_closes_the_dispatchers_todo(desk, on_update):
	desk.todo("TASK-1", DISPATCHER, "Open", module.RULE_NAME)
	desk.todo("TASK-1", TECHNICIAN, "Open")

	on_update(saved_visit(assignment_status="Offered"))

	assert desk.statuses() == {("TASK-1", DISPATCHER): "Closed", ("TASK-1", TECHNICIAN): "Open"}


def test_a_visit_that_still_needs_a_person_keeps_the_dispatchers_todo_open_when_it_is_saved(desk, on_update):
	desk.todo("TASK-1", DISPATCHER, "Open", module.RULE_NAME)

	on_update(saved_visit(assignment_status="Needs a Person"))

	assert desk.statuses() == {("TASK-1", DISPATCHER): "Open"}
	desk.rule.do_assignment.assert_not_called()


def test_a_visit_given_a_contractor_by_a_save_has_the_dispatchers_todo_closed(desk, on_update):
	desk.todo("TASK-1", DISPATCHER, "Open", module.RULE_NAME)

	on_update(saved_visit(assignment_status="Needs a Person", contractor="Coast Fitness Repair"))

	assert desk.statuses() == {("TASK-1", DISPATCHER): "Closed"}


# Turning the rule on


class Refused(Exception):
	pass


@pytest.fixture
def save_rule():
	"""Runs the Assignment Rule `validate` hook on a rule named `name`, turned off or on. Returns what the framework shows when it throws."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = lambda message: (_ for _ in ()).throw(Refused(message))

		def save(name, disabled):
			module.refuse_enabling(SimpleNamespace(name=name, disabled=disabled))

		yield save


def test_the_dispatcher_rule_cannot_be_turned_on_and_the_message_says_why(save_rule):
	with pytest.raises(Refused) as refused:
		save_rule("Visits that need a person", 0)

	assert str(refused.value) == (
		"Hub Core runs the rule Visits that need a person itself, so keep it turned off. The ERP would run it on every save of "
		"every Task, close the ToDos of a technician and open again the ToDos a person closed. Add dispatchers to the rule: the "
		"visit goes to one of them as soon as the rule has a user."
	)


def test_the_dispatcher_rule_may_be_saved_turned_off(save_rule):
	save_rule("Visits that need a person", 1)


def test_another_rule_may_be_turned_on(save_rule):
	save_rule("Support tickets", 0)
