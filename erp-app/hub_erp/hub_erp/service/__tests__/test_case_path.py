# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import case_path as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.billing, "to_order_count", return_value=0) as to_order_count,
		mock.patch.object(module.billing, "parts_done", return_value=False) as parts_done,
		mock.patch.object(module.billing, "quotation_to_order", return_value=None),
	):
		frappe.whitelist = lambda *args, **kwargs: lambda function: function
		frappe.has_permission.return_value = True
		frappe.get_all.return_value = []
		frappe.get_list.return_value = []
		frappe.db.get_value.return_value = None
		yield SimpleNamespace(frappe=frappe, to_order_count=to_order_count, parts_done=parts_done)


class Claim(SimpleNamespace):
	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)


def claim(**values):
	return Claim(
		**{
			"name": "WC-1",
			"status": "Open",
			"issue": "ISS-1",
			"sales_order": None,
			"parts": [],
			**values,
		}
	)


def part(action="Add", delivery_doctype=None, delivery_name=None):
	return SimpleNamespace(
		action=action,
		delivery_doctype=delivery_doctype,
		delivery_name=delivery_name,
		get=lambda fieldname, default=None: {"delivery_name": delivery_name}.get(fieldname, default),
	)


def test_a_record_of_another_doctype_is_refused(site):
	site.frappe.throw.side_effect = RuntimeError
	with pytest.raises(RuntimeError):
		module.case_path("Customer", "C-1")


def test_the_claim_of_an_issue_is_its_newest_claim_that_is_not_cancelled(site):
	site.frappe.get_all.side_effect = [["WC-9"], []]
	site.frappe.get_doc.return_value = claim(name="WC-9")
	module.case_path("Issue", "ISS-1")
	filters = site.frappe.get_all.call_args_list[0].kwargs
	assert filters["filters"] == {"issue": "ISS-1", "status": ("!=", "Cancelled")}
	assert filters["order_by"] == "creation desc"
	site.frappe.get_doc.assert_called_once_with("Warranty Claim", "WC-9")


@pytest.mark.parametrize(
	("doctype", "field"), [("Sales Order", "warranty_claim"), ("Task", "warranty_claim")]
)
def test_a_sales_order_and_a_visit_name_their_claim(site, doctype, field):
	site.frappe.db.get_value.return_value = "WC-1"
	site.frappe.get_doc.return_value = claim()
	result = module.case_path(doctype, "X-1")
	site.frappe.db.get_value.assert_any_call(doctype, "X-1", field)
	assert result["claim"] == "WC-1"


def test_a_delivery_note_is_in_the_chain_of_the_claim_of_its_order(site):
	site.frappe.get_all.side_effect = [["SO-1"], []]
	site.frappe.db.get_value.return_value = "WC-1"
	site.frappe.get_doc.return_value = claim()
	assert module.case_path("Delivery Note", "DN-1")["claim"] == "WC-1"
	site.frappe.db.get_value.assert_any_call("Sales Order", "SO-1", "warranty_claim")


def test_an_order_of_no_claim_has_no_path(site):
	site.frappe.db.get_value.return_value = None
	assert module.case_path("Sales Order", "SO-1") is None
	site.frappe.get_doc.assert_not_called()


def test_a_claim_the_caller_may_not_read_has_no_path(site):
	site.frappe.has_permission.side_effect = lambda doctype, *args, **kwargs: doctype != "Warranty Claim"
	site.frappe.db.get_value.return_value = "WC-1"
	assert module.case_path("Sales Order", "SO-1") is None


def test_the_step_that_is_this_record_says_so_and_the_next_step_is_named(site):
	site.frappe.get_doc.return_value = claim(parts=[part()], sales_order="SO-1")
	site.frappe.db.get_value.side_effect = lambda doctype, name, field=None: (
		1 if field == "docstatus" else None
	)
	result = module.case_path("Warranty Claim", "WC-1")
	assert result["next"] == "shipped"
	assert [(step["key"], step["this"]) for step in result["steps"]] == [
		("case", False),
		("claim", True),
		("order", False),
		("shipped", False),
		("visit", False),
	]


def test_a_step_of_a_doctype_the_caller_may_not_read_is_hidden(site):
	site.frappe.has_permission.side_effect = lambda doctype, *args, **kwargs: doctype != "Task"
	site.frappe.get_doc.return_value = claim()
	site.frappe.get_all.return_value = []
	steps = {step["key"]: step["state"] for step in module.case_path("Warranty Claim", "WC-1")["steps"]}
	assert steps["visit"] == "hidden"


def test_a_delivery_note_that_is_not_submitted_is_the_shipment_the_bar_shows(site):
	site.frappe.get_all.side_effect = [["SO-1"], []]
	site.frappe.db.get_value.return_value = "WC-1"
	site.frappe.get_doc.return_value = claim(parts=[part()], sales_order="SO-1")
	steps = {step["key"]: step for step in module.case_path("Delivery Note", "DN-9")["steps"]}
	assert (steps["shipped"]["doctype"], steps["shipped"]["name"], steps["shipped"]["this"]) == (
		"Delivery Note",
		"DN-9",
		True,
	)


def test_with_two_claims_on_the_issue_each_form_says_which_try_it_follows(site):
	site.frappe.get_list.return_value = ["WC-1", "WC-2"]
	site.frappe.get_doc.side_effect = lambda doctype, name: claim(name=name)
	newer = module.case_path("Warranty Claim", "WC-2")
	older = module.case_path("Warranty Claim", "WC-1")
	assert (newer["issue"], newer["claim_position"], newer["claim_count"]) == ("ISS-1", 2, 2)
	assert (older["claim_position"], older["claim_count"]) == (1, 2)


def test_the_tries_are_the_claims_of_the_issue_that_are_not_cancelled_that_the_caller_may_read_oldest_first(
	site,
):
	site.frappe.get_list.return_value = ["WC-1", "WC-2"]
	site.frappe.get_doc.return_value = claim(name="WC-2")
	module.case_path("Warranty Claim", "WC-2")
	kwargs = site.frappe.get_list.call_args.kwargs
	assert site.frappe.get_list.call_args.args == ("Warranty Claim",)
	assert kwargs["filters"] == {"issue": "ISS-1", "status": ("!=", "Cancelled")}
	assert kwargs["order_by"] == "creation asc, name asc"


def test_the_issue_bar_follows_its_newest_claim_and_says_it_is_the_last_try(site):
	site.frappe.get_all.side_effect = [["WC-2"], []]
	site.frappe.get_list.return_value = ["WC-1", "WC-2"]
	site.frappe.get_doc.return_value = claim(name="WC-2")
	result = module.case_path("Issue", "ISS-1")
	assert (result["claim"], result["claim_position"], result["claim_count"]) == ("WC-2", 2, 2)


def test_a_single_claim_has_no_try_numbers(site):
	site.frappe.get_list.return_value = ["WC-1"]
	site.frappe.get_doc.return_value = claim()
	result = module.case_path("Warranty Claim", "WC-1")
	assert (result["claim_position"], result["claim_count"]) == (None, None)


def test_a_claim_of_no_issue_has_no_try_numbers_and_counts_nothing(site):
	site.frappe.get_doc.return_value = claim(issue=None)
	result = module.case_path("Warranty Claim", "WC-1")
	assert (result["issue"], result["claim_position"], result["claim_count"]) == (None, None, None)
	site.frappe.get_list.assert_not_called()


def test_a_cancelled_claim_opened_on_its_own_form_has_no_try_numbers(site):
	site.frappe.get_list.return_value = ["WC-1", "WC-2"]
	site.frappe.get_doc.return_value = claim(name="WC-3", status="Cancelled")
	result = module.case_path("Warranty Claim", "WC-3")
	assert (result["claim_position"], result["claim_count"]) == (None, None)
