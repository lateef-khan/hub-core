# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import case_issue_types as module
from hub_erp.service import custom_fields


class Row(dict):
	__getattr__ = dict.get


class FakeIssue:
	"""The parts of an Issue the check reads: its old Link and the rows of its Table MultiSelect."""

	def __init__(self, issue_type=None, picked=(), saved=None, saved_issue_type=None):
		self.values = {"issue_type": issue_type}
		self.issue_types = [SimpleNamespace(issue_type=name) for name in picked]
		self.saved = saved
		self.saved_issue_type = saved_issue_type

	def get_doc_before_save(self):
		if self.saved is None and self.saved_issue_type is None:
			return None
		return FakeIssue(issue_type=self.saved_issue_type, picked=self.saved or ())

	def get(self, fieldname):
		return self.issue_types if fieldname == "issue_types" else self.values.get(fieldname)

	def set(self, fieldname, value):
		self.values[fieldname] = value

	def append(self, fieldname, row):
		assert fieldname == "issue_types"
		self.issue_types.append(SimpleNamespace(**row))

	@property
	def picked(self):
		return [row.issue_type for row in self.issue_types]


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "make_property_setter") as setter,
	):
		frappe.throw.side_effect = RuntimeError
		frappe.get_all.return_value = []
		frappe.db.exists.return_value = True
		frappe.db.get_value.return_value = None
		yield SimpleNamespace(frappe=frappe, setter=setter)


def test_the_issue_fields_of_hub_core_follow_the_new_field_that_sits_where_the_single_one_was():
	with (
		mock.patch.object(custom_fields, "create_custom_fields") as create,
		mock.patch.object(custom_fields, "last_native_field", return_value="last"),
	):
		custom_fields.apply_custom_fields()

	issue_fields = create.call_args.args[0]["Issue"]
	where = {field["fieldname"]: field["insert_after"] for field in issue_fields}

	assert (where["issue_types"], where["serial_no"], where["item_code"]) == (
		"issue_type",
		"issue_types",
		"serial_no",
	)
	assert where["resolution_type"] == "resolution_details"
	assert {field["fieldname"]: field["fieldtype"] for field in issue_fields}[
		"issue_types"
	] == "Table MultiSelect"


def test_the_single_field_is_hidden_and_taken_out_of_the_list_filters(site):
	assert module.apply_case_issue_types() == ["hidden", "in_standard_filter"]

	assert site.setter.call_args_list == [
		mock.call("Issue", "issue_type", "hidden", 1, "Check"),
		mock.call("Issue", "issue_type", "in_standard_filter", 0, "Check"),
	]


def test_a_second_run_changes_nothing(site):
	site.frappe.db.get_value.side_effect = lambda _doctype, where, _field: (
		"1" if where["property"] == "hidden" else "0"
	)

	assert module.apply_case_issue_types() == []
	site.setter.assert_not_called()


def test_a_site_without_issue_is_left_alone(site):
	site.frappe.db.exists.return_value = False

	assert module.apply_case_issue_types() == []
	site.setter.assert_not_called()


def test_two_types_on_one_case_are_accepted(site):
	issue = FakeIssue(picked=["Refund", "Setup"])

	module.check_case_issue_types(issue)

	assert issue.picked == ["Refund", "Setup"]


def test_a_group_cannot_be_picked(site):
	site.frappe.get_all.return_value = ["Billing"]
	issue = FakeIssue(picked=["Billing", "Refund"])

	with pytest.raises(RuntimeError):
		module.check_case_issue_types(issue)

	site.frappe.get_all.assert_called_once_with(
		"Issue Type", filters={"name": ["in", ["Billing", "Refund"]], "is_group": 1}, pluck="name"
	)
	assert site.frappe.throw.call_args.args[0] == "Issue Type Billing is a group. Pick a type inside it."


def test_a_group_the_case_already_had_does_not_stop_it_saving(site):
	site.frappe.get_all.return_value = []
	issue = FakeIssue(picked=["Billing", "Refund"], saved=["Billing"])

	module.check_case_issue_types(issue)

	site.frappe.get_all.assert_called_once_with(
		"Issue Type", filters={"name": ["in", ["Refund"]], "is_group": 1}, pluck="name"
	)


def test_a_case_from_before_the_change_whose_saved_issue_type_is_a_group_still_saves(site):
	site.frappe.get_all.side_effect = lambda doctype, filters, pluck: [
		name for name in filters["name"][1] if name == "Billing"
	]
	issue = FakeIssue(issue_type="Billing", saved_issue_type="Billing")

	module.check_case_issue_types(issue)

	site.frappe.throw.assert_not_called()
	assert issue.values["issue_type"] is None
	assert issue.picked == ["Billing"]


def test_a_value_written_to_the_hidden_field_moves_to_the_new_one(site):
	issue = FakeIssue(issue_type="Refund", picked=["Setup"])

	module.check_case_issue_types(issue)

	assert issue.values["issue_type"] is None
	assert issue.picked == ["Setup", "Refund"]


def test_a_value_in_the_hidden_field_that_the_new_one_has_is_not_added_twice(site):
	issue = FakeIssue(issue_type="Refund", picked=["Refund"])

	module.check_case_issue_types(issue)

	assert issue.picked == ["Refund"]


def test_a_group_written_to_the_hidden_field_is_refused_too(site):
	site.frappe.get_all.return_value = ["Billing"]

	with pytest.raises(RuntimeError):
		module.check_case_issue_types(FakeIssue(issue_type="Billing"))


def test_a_case_with_no_type_is_not_checked_against_the_tree(site):
	module.check_case_issue_types(FakeIssue())

	site.frappe.get_all.assert_not_called()


def case(name, status, opened, *types):
	return Row(name=name, status=status, opening_date=opened, types=list(types))


def test_a_case_with_two_types_is_listed_under_both_and_one_with_none_under_not_set():
	two = case("ISS-1", "Open", date(2026, 1, 5), "Refund", "Setup")
	one = case("ISS-2", "Closed", date(2026, 1, 6), "Refund")
	none = case("ISS-3", "Open", date(2026, 1, 7))

	grouped = module.types_of_cases([two, one, none])

	assert {issue_type: [c.name for c in cases] for issue_type, cases in grouped.items()} == {
		"Refund": ["ISS-1", "ISS-2"],
		"Setup": ["ISS-1"],
		"Not set": ["ISS-3"],
	}
	assert list(grouped) == ["Refund", "Setup", "Not set"]


def test_the_cases_are_read_with_the_types_of_their_rows_each_once_and_in_row_order(site):
	site.frappe.get_list.return_value = [
		Row(name="ISS-1", status="Open", opening_date=date(2026, 1, 5)),
		Row(name="ISS-2", status="Open", opening_date=date(2026, 1, 6)),
	]
	site.frappe.get_all.return_value = [
		Row(parent="ISS-1", issue_type="Setup"),
		Row(parent="ISS-1", issue_type="Refund"),
		Row(parent="ISS-1", issue_type="Setup"),
	]
	filters = Row(from_date="2026-01-01", to_date="2026-01-31", customer="Acme", priority=None)

	cases = module.cases_with_types(filters)

	assert [(c["name"], c["types"]) for c in cases] == [("ISS-1", ["Setup", "Refund"]), ("ISS-2", [])]
	assert site.frappe.get_list.call_args.kwargs["filters"] == {
		"opening_date": ["between", ["2026-01-01", "2026-01-31"]],
		"customer": "Acme",
	}
	assert site.frappe.get_all.call_args.kwargs["filters"] == {
		"parenttype": "Issue",
		"parentfield": "issue_types",
		"parent": ["in", ("ISS-1", "ISS-2")],
	}
