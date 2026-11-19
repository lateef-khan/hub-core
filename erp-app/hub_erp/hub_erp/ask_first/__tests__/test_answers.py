# License: MIT

import json
from unittest import mock

import pytest

from hub_erp.ask_first import answers as module
from hub_erp.ask_first import questions as questions_module

PACKERS = "acme_custom.shipping.packers.packer_options"


class Refused(Exception):
	"""Stands in for frappe.ValidationError, which `frappe.throw` raises."""


def throw(message, *args, **kwargs):
	raise Refused(message)


@pytest.fixture
def site():
	"""The installed apps' `hub_erp_ask_first` as `frappe.get_hooks` gathers a dict key (each action a list of every
	app's fields, in install order), the company's option methods, and the Employees on the site."""
	state = {
		"hooks": {},
		"methods": {PACKERS: lambda action=None: [{"value": "EMP-1", "label": "Ann Lee"}, "EMP-2"]},
		"employees": {"EMP-1": {"department": "Warehouse - AM"}, "EMP-9": {"department": "Office - AM"}},
	}

	def exists(doctype, filters):
		row = state["employees"].get(filters.get("name")) if doctype == "Employee" else None
		return row is not None and all(
			row.get(key) == value for key, value in filters.items() if key != "name"
		)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(questions_module, "frappe", frappe),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_hooks.side_effect = lambda key: state["hooks"].get(key, {})
		frappe.call.side_effect = lambda path, **kwargs: state["methods"][path](**kwargs)
		frappe.throw.side_effect = throw
		frappe.parse_json = json.loads
		frappe.db.exists.side_effect = exists
		frappe.flags = {}
		yield state


def packer_question(**extra):
	return {
		"fieldname": "packer",
		"label": "Picked By",
		"fieldtype": "Select",
		"options_method": PACKERS,
		"reqd": 1,
		**extra,
	}


def test_the_boot_has_every_apps_questions_for_each_action(site):
	note = {"fieldname": "note", "label": "Note", "fieldtype": "Data"}
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question(), note]}
	bootinfo = {}

	questions_module.extend_boot(bootinfo)

	assert bootinfo == {"hub_erp_ask_first": {"make_pick_sheets": [packer_question(), note]}}


def test_a_later_app_replaces_an_earlier_apps_question_of_the_same_name(site):
	later = packer_question(label="Packer")
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question(), later]}
	bootinfo = {}

	questions_module.extend_boot(bootinfo)

	assert bootinfo == {"hub_erp_ask_first": {"make_pick_sheets": [later]}}


def test_an_answer_from_the_options_is_handed_to_the_company_code_while_the_action_runs(site):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with module.asking("make_pick_sheets", '{"packer": "EMP-1", "stray": "x"}') as answers:
		assert answers == {"packer": "EMP-1"}
		assert module.current_answers("make_pick_sheets") == {"packer": "EMP-1"}
		assert module.current_answers("reserve_stock") is None

	assert module.current_answers("make_pick_sheets") is None


def test_a_plain_text_option_is_a_choice_too(site):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with module.asking("make_pick_sheets", {"packer": "EMP-2"}) as answers:
		assert answers == {"packer": "EMP-2"}


@pytest.mark.parametrize("given", [None, "{}", {"packer": ""}, {"packer": "   "}])
def test_a_required_question_with_no_answer_stops_the_action(site, given):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with pytest.raises(Refused, match="Answer Picked By."), module.asking("make_pick_sheets", given):
		pytest.fail("the action ran")


def test_a_select_answer_not_in_the_options_stops_the_action(site):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with (
		pytest.raises(Refused, match="EMP-9 is not a choice for Picked By."),
		module.asking("make_pick_sheets", {"packer": "EMP-9"}),
	):
		pytest.fail("the action ran")


def test_a_select_with_its_own_options_checks_against_them(site):
	shift = {"fieldname": "shift", "label": "Shift", "fieldtype": "Select", "options": "\nDay\nNight"}
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [shift]}

	with module.asking("make_pick_sheets", {"shift": "Night"}) as answers:
		assert answers == {"shift": "Night"}
	with pytest.raises(Refused), module.asking("make_pick_sheets", {"shift": "Noon"}):
		pytest.fail("the action ran")


def test_a_select_with_its_own_options_as_a_list_checks_against_them(site):
	shift = {
		"fieldname": "shift",
		"label": "Shift",
		"fieldtype": "Select",
		"options": ["Day", {"value": "Night", "label": "Night shift"}],
	}
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [shift]}

	with module.asking("make_pick_sheets", {"shift": "Night"}) as answers:
		assert answers == {"shift": "Night"}
	with pytest.raises(Refused), module.asking("make_pick_sheets", {"shift": "Noon"}):
		pytest.fail("the action ran")


def test_a_link_answer_must_be_in_the_filtered_list(site):
	site["methods"][PACKERS] = lambda action=None: {"department": "Warehouse - AM"}
	packer = {
		"fieldname": "packer",
		"label": "Picked By",
		"fieldtype": "Link",
		"options": "Employee",
		"options_method": PACKERS,
	}
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer]}

	with module.asking("make_pick_sheets", {"packer": "EMP-1"}) as answers:
		assert answers == {"packer": "EMP-1"}
	with (
		pytest.raises(Refused, match="EMP-9 is not a choice for Picked By."),
		module.asking("make_pick_sheets", {"packer": "EMP-9"}),
	):
		pytest.fail("the action ran")


def test_an_action_with_no_questions_runs_with_no_answers(site):
	with module.asking("make_pick_sheets", {"packer": "EMP-1"}) as answers:
		assert answers == {}
		assert module.current_answers("make_pick_sheets") == {}


@pytest.mark.parametrize(
	"typo",
	[{"fieldtype": "select"}, {"reqired": 1}],
	ids=["misspelt fieldtype", "misspelt key"],
)
def test_a_question_with_a_typo_stops_the_action_and_does_not_take_any_answer(site, typo):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question(**typo)]}

	with (
		pytest.raises(Refused, match="make_pick_sheets"),
		module.asking("make_pick_sheets", {"packer": "EMP-9"}),
	):
		pytest.fail("the action ran")


def test_a_question_with_no_fieldname_leaves_the_questions_out_of_the_boot_and_logs_why(site):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [{"label": "Picked By", "fieldtype": "Data"}]}
	bootinfo = {}

	with mock.patch.object(questions_module, "frappe") as frappe:
		frappe.get_hooks.side_effect = lambda key: site["hooks"].get(key, {})
		questions_module.extend_boot(bootinfo)

	assert bootinfo == {"hub_erp_ask_first": {}}
	assert "make_pick_sheets" in frappe.log_error.call_args.kwargs["message"]


@pytest.mark.parametrize("given", ['["EMP-1"]', ["EMP-1"], "not json"])
def test_answers_that_are_not_a_dict_stop_the_action_with_a_message(site, given):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with pytest.raises(Refused), module.asking("make_pick_sheets", given):
		pytest.fail("the action ran")


def link_packer_question(**extra):
	return {"fieldname": "packer", "label": "Picked By", "fieldtype": "Link", "options": "Employee", **extra}


@pytest.mark.parametrize(
	"given", [{"packer": ["!=", ""]}, {"packer": ["like", "%"]}, '{"packer": ["like", "%"]}']
)
def test_a_link_answer_that_is_a_filter_stops_the_action_without_asking_the_database(site, given):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [link_packer_question()]}

	with (
		pytest.raises(Refused, match="could not be read"),
		module.asking("make_pick_sheets", given),
	):
		pytest.fail("the action ran")

	module.frappe.db.exists.assert_not_called()


@pytest.mark.parametrize("given", [{"packer": ["EMP-1"]}, {"packer": {"value": "EMP-1"}}])
def test_a_select_answer_that_is_not_a_plain_value_stops_the_action_with_a_message(site, given):
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [packer_question()]}

	with pytest.raises(Refused, match="could not be read"), module.asking("make_pick_sheets", given):
		pytest.fail("the action ran")


@pytest.mark.parametrize(
	"options", [{}, {"options": ""}, {"options": ["Employee"]}], ids=["none", "blank", "list"]
)
def test_a_link_question_with_no_doctype_stops_the_action_as_set_up_wrong(site, options):
	question = {key: value for key, value in link_packer_question().items() if key != "options"}
	site["hooks"]["hub_erp_ask_first"] = {"make_pick_sheets": [{**question, **options}]}

	with (
		pytest.raises(Refused, match="set up wrong"),
		module.asking("make_pick_sheets", {"packer": "EMP-1"}),
	):
		pytest.fail("the action ran")
