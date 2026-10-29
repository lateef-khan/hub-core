# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import claims as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer


def answer(parts_until=None, labor_until=None, today=date(2026, 10, 21)):
	return CoverageAnswer(
		parts_covered_until=parts_until,
		labor_covered_until=labor_until,
		parts_covered=parts_until is not None and today <= parts_until,
		labor_covered=labor_until is not None and today <= labor_until,
		coverages=(),
	)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "terms") as terms,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "formatdate", side_effect=str),
	):
		coverage.resolve.return_value = answer()
		yield mock.Mock(frappe=frappe, coverage=coverage, terms=terms)


class Claim(SimpleNamespace):
	"""A Warranty Claim as the hook sees it."""

	def is_new(self):
		return self.new

	def has_value_changed(self, fieldname):
		return self.changed == fieldname

	def get(self, fieldname):
		return getattr(self, fieldname)


def claim(**values):
	return Claim(
		**{
			"serial_no": "SN-1",
			"complaint_date": date(2026, 10, 21),
			"parts_covered": 0,
			"labor_covered": 0,
			"parts": [],
			"new": True,
			"changed": None,
			**values,
		}
	)


def test_the_sentence_says_covered_until_ended_on_or_not_covered(site):
	line = module.coverage_line(answer(parts_until=date(2027, 1, 1), labor_until=date(2026, 1, 1)))
	assert line == "Parts covered until 2027-01-01. Labor coverage ended on 2026-01-01."
	assert module.coverage_line(answer()) == "Parts not covered. Labor not covered."


def test_the_sentence_names_each_component_for_life_until_a_date_or_ended(site):
	# The design's banner for a unit bought on 1 May 2026.
	bought = CoverageAnswer(
		parts_covered_until=date(2029, 5, 1),
		labor_covered_until=date(2026, 5, 1),
		parts_covered=True,
		labor_covered=False,
		coverages=("WC-7",),
		components=(
			ComponentAnswer(component="Frame", covered_until=None, covered=True, lifetime=True),
			ComponentAnswer(component="Motor", covered_until=None, covered=True, lifetime=True),
			ComponentAnswer(component="Deck", covered_until=date(2034, 5, 1), covered=True, lifetime=False),
		),
	)
	assert module.coverage_line(bought) == (
		"Parts covered until 2029-05-01. Labor coverage ended on 2026-05-01. Frame: lifetime. Motor: lifetime. "
		"Deck covered until 2034-05-01."
	)


def test_a_part_line_starts_covered_as_the_coverage_says_of_its_component(site):
	site.terms.component_of_item.return_value = "Motor"
	site.coverage.resolve.return_value = CoverageAnswer(
		parts_covered_until=date(2026, 1, 1),
		labor_covered_until=None,
		parts_covered=False,
		labor_covered=False,
		coverages=("WC-7",),
		components=(ComponentAnswer(component="Motor", covered_until=None, covered=True, lifetime=True),),
	)
	assert module.part_coverage("SN-1", "P-MOTOR", "2026-10-21", 0) == {
		"warranty_component": "Motor",
		"covered": 1,
	}
	site.coverage.resolve.assert_called_once_with("SN-1", "2026-10-21")


def test_a_part_line_of_the_default_parts_starts_as_the_coverage_says_not_the_claims_parts_covered(site):
	site.terms.component_of_item.return_value = "Parts"
	site.coverage.resolve.return_value = answer(parts_until=date(2027, 1, 1))
	assert module.part_coverage("SN-1", "P-BELT", "2026-10-21", "0")["covered"] == 1


def test_a_part_line_of_a_claim_with_no_unit_starts_as_the_claims_parts_covered(site):
	site.terms.component_of_item.return_value = "Parts"
	assert module.part_coverage(None, "P-BELT", "2026-10-21", "1")["covered"] == 1
	assert module.part_coverage(None, "P-BELT", "2026-10-21", "0")["covered"] == 0


def test_each_part_line_shows_the_component_its_item_group_falls_under(site):
	site.terms.component_of_item.side_effect = {"P-MOTOR": "Motor", "P-BELT": "Parts"}.get
	claim = SimpleNamespace(
		parts=[
			SimpleNamespace(item_code="P-MOTOR"),
			SimpleNamespace(item_code="P-BELT"),
			SimpleNamespace(item_code=""),
		]
	)
	claim.get = lambda field: getattr(claim, field)
	module.fill_part_components(claim)
	assert [row.warranty_component for row in claim.parts] == ["Motor", "Parts", None]


def test_a_new_claim_takes_the_answer_of_the_coverage_on_the_day_of_the_complaint(site):
	site.coverage.resolve.return_value = answer(parts_until=date(2027, 1, 1), labor_until=date(2026, 1, 1))
	new = claim()
	module.fill_coverage(new)
	site.coverage.resolve.assert_called_once_with("SN-1", date(2026, 10, 21))
	assert (new.parts_covered, new.labor_covered) == (1, 0)


def test_a_claim_whose_unit_changes_takes_the_answer_again(site):
	site.coverage.resolve.return_value = answer(parts_until=date(2027, 1, 1), labor_until=date(2027, 1, 1))
	saved = claim(new=False, changed="serial_no")
	module.fill_coverage(saved)
	assert (saved.parts_covered, saved.labor_covered) == (1, 1)


def test_a_later_save_keeps_what_a_person_set(site):
	site.coverage.resolve.return_value = answer(parts_until=date(2027, 1, 1), labor_until=date(2027, 1, 1))
	saved = claim(new=False, parts_covered=0, labor_covered=1)
	module.fill_coverage(saved)
	assert (saved.parts_covered, saved.labor_covered) == (0, 1)


def test_a_claim_with_no_unit_keeps_its_checks(site):
	no_unit = claim(serial_no=None, parts_covered=1)
	module.fill_coverage(no_unit)
	site.coverage.resolve.assert_not_called()
	assert no_unit.parts_covered == 1


def test_a_part_row_needs_a_quantity(site):
	site.frappe.throw.side_effect = RuntimeError
	module.check_parts(claim(parts=[SimpleNamespace(idx=1, item_code="BELT", qty=2)]))
	with pytest.raises(RuntimeError):
		module.check_parts(claim(parts=[SimpleNamespace(idx=2, item_code="BELT", qty=0)]))


class Issue(SimpleNamespace):
	def get(self, field):
		return getattr(self, field, None)


def test_a_case_made_from_a_unit_is_the_owners(site):
	site.frappe.db.get_value.return_value = "Jane Alvarez"
	issue = Issue(serial_no="T85-JA-0001", customer=None)
	module.fill_customer_from_unit(issue)
	site.frappe.db.get_value.assert_called_once_with("Serial No", "T85-JA-0001", "customer")
	assert issue.customer == "Jane Alvarez"


@pytest.mark.parametrize("url", ["https://chat.example.com/c/1", "http://chat.local", "", None])
def test_the_conversation_may_be_empty_or_a_web_address(site, url):
	module.check_conversation_url(SimpleNamespace(conversation_url=url, get=lambda _field: url))
	site.frappe.throw.assert_not_called()


@pytest.mark.parametrize(
	"url", ["javascript:alert(1)", "data:text/html,x", "ftp://x", "//evil.example", "plain text"]
)
def test_the_conversation_that_is_not_a_web_address_is_refused(site, url):
	site.frappe.throw.side_effect = RuntimeError
	with pytest.raises(RuntimeError):
		module.check_conversation_url(SimpleNamespace(conversation_url=url, get=lambda _field: url))


def test_the_coverage_is_shown_only_to_a_user_who_reads_issues_or_claims(site):
	site.frappe.has_permission.return_value = False
	site.frappe.throw.side_effect = RuntimeError
	with pytest.raises(RuntimeError):
		module.coverage_of("SN-1")
	site.coverage.resolve.assert_not_called()


def test_the_claim_made_from_an_issue_keeps_its_link_customer_and_text(site):
	issue = SimpleNamespace(
		name="ISS-1",
		serial_no="SN-1",
		item_code="TREADMILL",
		customer="Issue customer",
		company="Acme",
		description=None,
		subject="Belt <slips>",
		raised_by="a@example.com",
	)
	site.frappe.get_doc.return_value = issue
	issue.check_permission = mock.Mock()
	new = claim(new=True)
	new.update = lambda values: new.__dict__.update(values)
	site.frappe.new_doc.return_value = new
	with mock.patch.object(module, "escape_html", side_effect=lambda text: text.replace("<", "&lt;")):
		made = module.make_warranty_claim("ISS-1")
	assert made.customer == "Issue customer"
	assert made.issue == "ISS-1"
	assert made.complaint == "Belt &lt;slips>"


def issue_doc(status="Open"):
	issue = SimpleNamespace(name="ISS-1", status=status, flags=SimpleNamespace())
	issue.save = mock.Mock()
	issue.add_comment = mock.Mock()
	return issue


def claim_row(site, issue="ISS-1", status="Closed", other_open=None, issue_status="Open"):
	"""The claim `WC-1` as the database has it, the other claim of its Issue that is open (or none), and the Issue."""
	site.frappe.db.get_value.return_value = (issue, status)
	site.frappe.db.exists.return_value = other_open
	site.issue = issue_doc(issue_status)
	site.frappe.get_doc.return_value = site.issue


def test_the_last_claim_to_close_resolves_its_issue_with_the_systems_rights(site):
	claim_row(site)
	module.resolve_issue_of("WC-1")
	assert site.issue.status == "Resolved"
	assert site.issue.flags.ignore_permissions is True
	site.issue.save.assert_called_once_with()
	assert "WC-1" in site.issue.add_comment.call_args.args[1]


def test_a_claim_document_does_the_same_as_its_name(site):
	claim_row(site)
	module.resolve_issue_of(SimpleNamespace(name="WC-1", has_value_changed=lambda fieldname: True))
	assert site.issue.status == "Resolved"


def test_a_closed_claim_edited_without_a_new_status_does_not_resolve_the_issue_again(site):
	claim_row(site)
	module.resolve_issue_of(SimpleNamespace(name="WC-1", has_value_changed=lambda fieldname: False))
	site.issue.save.assert_not_called()


def test_an_issue_with_another_open_claim_stays_open(site):
	claim_row(site, other_open="WC-2")
	module.resolve_issue_of("WC-1")
	assert site.issue.status == "Open"
	site.issue.save.assert_not_called()


def test_the_open_work_that_counts_is_another_claim_not_closed_or_cancelled_and_an_rma_not_completed_or_cancelled(
	site,
):
	claim_row(site)
	module.resolve_issue_of("WC-1")
	assert [call.args for call in site.frappe.db.exists.call_args_list] == [
		(
			"Warranty Claim",
			{"issue": "ISS-1", "name": ("!=", "WC-1"), "status": ("not in", ("Closed", "Cancelled"))},
		),
		("RMA", {"issue": "ISS-1", "status": ("not in", ("Draft", "Completed", "Cancelled"))}),
	]


def test_an_issue_with_an_open_rma_stays_open_when_its_last_claim_closes(site):
	claim_row(site)
	site.frappe.db.exists.side_effect = lambda doctype, _filters: "RMA-1" if doctype == "RMA" else None
	module.resolve_issue_of("WC-1")
	site.issue.save.assert_not_called()


def rma_row(site, issue="ISS-1", other_open=None, issue_status="Open"):
	"""The RMA `RMA-1` of the Issue, the other open work of the Issue (or none), and the Issue."""
	site.frappe.db.get_value.return_value = issue
	site.frappe.db.exists.return_value = other_open
	site.issue = issue_doc(issue_status)
	site.frappe.get_doc.return_value = site.issue


def test_the_last_rma_to_complete_resolves_its_issue_and_says_why(site):
	rma_row(site)
	module.resolve_issue_of_rma("RMA-1")
	assert site.issue.status == "Resolved"
	assert site.issue.flags.ignore_permissions is True
	assert "RMA-1" in site.issue.add_comment.call_args.args[1]
	assert site.frappe.db.exists.call_args_list[1].args == (
		"RMA",
		{
			"issue": "ISS-1",
			"name": ("!=", "RMA-1"),
			"status": ("not in", ("Draft", "Completed", "Cancelled")),
		},
	)


def test_an_rma_whose_issue_has_an_open_claim_leaves_the_issue_open(site):
	rma_row(site, other_open="WC-1")
	module.resolve_issue_of_rma("RMA-1")
	site.issue.save.assert_not_called()


def test_an_rma_with_no_issue_has_nothing_to_resolve(site):
	rma_row(site, issue=None)
	module.resolve_issue_of_rma("RMA-1")
	site.frappe.get_doc.assert_not_called()


@pytest.mark.parametrize("status", ["Open", "Work In Progress"])
def test_a_claim_that_is_not_closed_or_cancelled_leaves_its_issue_alone(site, status):
	claim_row(site, status=status)
	module.resolve_issue_of("WC-1")
	site.issue.save.assert_not_called()


def matches(row, filters):
	for field, wanted in filters.items():
		if isinstance(wanted, tuple):
			operator, value = wanted
			if (operator == "!=" and row[field] == value) or (operator == "not in" and row[field] in value):
				return False
		elif row[field] != wanted:
			return False
	return True


def issue_work(site, claims, rmas, closing=None):
	"""ISS-1 with the claims and RMAs (name to status) the database has; `closing` is the claim the hook reads."""
	rows = {"Warranty Claim": claims, "RMA": rmas}
	site.frappe.db.exists.side_effect = lambda doctype, filters: next(
		(
			name
			for name, status in rows[doctype].items()
			if matches({"issue": "ISS-1", "name": name, "status": status}, filters)
		),
		None,
	)
	site.frappe.db.get_value.return_value = ("ISS-1", claims.get(closing)) if closing else "ISS-1"
	site.issue = issue_doc()
	site.frappe.get_doc.return_value = site.issue


def test_closing_the_last_claim_resolves_an_issue_whose_only_rma_is_a_draft(site):
	issue_work(site, claims={"WC-1": "Closed"}, rmas={"RMA-1": "Draft"}, closing="WC-1")
	module.resolve_issue_of("WC-1")
	assert site.issue.status == "Resolved"


def test_closing_the_last_claim_leaves_the_issue_open_while_a_submitted_rma_is_open(site):
	issue_work(site, claims={"WC-1": "Closed"}, rmas={"RMA-1": "Authorized"}, closing="WC-1")
	module.resolve_issue_of("WC-1")
	site.issue.save.assert_not_called()


def test_cancelling_the_last_open_rma_resolves_its_issue(site):
	issue_work(site, claims={"WC-1": "Closed"}, rmas={"RMA-1": "Cancelled"})
	module.resolve_issue_of_rma("RMA-1", "Cancelled")
	assert site.issue.status == "Resolved"
	assert "RMA-1" in site.issue.add_comment.call_args.args[1]


def test_cancelling_the_last_open_claim_resolves_its_issue(site):
	issue_work(site, claims={"WC-1": "Closed", "WC-2": "Cancelled"}, rmas={}, closing="WC-2")
	module.resolve_issue_of("WC-2")
	assert site.issue.status == "Resolved"
	assert "WC-2" in site.issue.add_comment.call_args.args[1]


def test_cancelling_a_claim_leaves_the_issue_open_while_other_work_is_open(site):
	issue_work(site, claims={"WC-1": "Open", "WC-2": "Cancelled"}, rmas={}, closing="WC-2")
	module.resolve_issue_of("WC-2")
	site.issue.save.assert_not_called()


def test_a_claim_with_no_issue_has_nothing_to_resolve(site):
	claim_row(site, issue=None)
	module.resolve_issue_of("WC-1")
	site.frappe.get_doc.assert_not_called()


@pytest.mark.parametrize("status", ["Resolved", "Closed"])
def test_an_issue_that_is_already_done_is_not_saved_again(site, status):
	claim_row(site, issue_status=status)
	module.resolve_issue_of("WC-1")
	site.issue.save.assert_not_called()
	assert site.issue.status == status


class Row(dict):
	__getattr__ = dict.get


def visit(*purposes):
	return Row(purposes=list(purposes))


def purpose(doctype, name):
	return Row(prevdoc_doctype=doctype, prevdoc_docname=name)


def test_a_resolved_issue_is_open_again_with_the_systems_rights_and_a_note(site):
	site.issue = issue_doc("Resolved")
	site.frappe.get_doc.return_value = site.issue
	module.reopen_issue("ISS-1", "Open again: Delivery Note DN-1 is cancelled.")
	assert site.issue.status == "Open"
	assert site.issue.flags.ignore_permissions is True
	site.issue.save.assert_called_once_with()
	site.issue.add_comment.assert_called_once_with("Info", "Open again: Delivery Note DN-1 is cancelled.")


@pytest.mark.parametrize("status", ["Closed", "Open", "Replied", "On Hold"])
def test_an_issue_that_is_not_resolved_is_not_opened_again(site, status):
	site.issue = issue_doc(status)
	site.frappe.get_doc.return_value = site.issue
	module.reopen_issue("ISS-1", "note")
	assert site.issue.status == status
	site.issue.save.assert_not_called()


def test_a_maintenance_visit_resolves_the_issue_of_each_claim_it_serves():
	with mock.patch.object(module, "resolve_issue_of") as resolve:
		module.on_maintenance_visit_submit(
			visit(
				purpose("Warranty Claim", "WC-1"),
				purpose("Sales Order", "SO-1"),
				purpose("Warranty Claim", "WC-2"),
			)
		)
	assert [call.args[0] for call in resolve.call_args_list] == ["WC-1", "WC-2"]


def test_a_maintenance_visit_with_no_claim_resolves_nothing():
	with mock.patch.object(module, "resolve_issue_of") as resolve:
		module.on_maintenance_visit_submit(visit(purpose(None, None)))
	resolve.assert_not_called()


def test_the_open_claim_of_an_issue_is_its_newest_one_that_is_not_closed_or_cancelled(site):
	site.frappe.get_all.return_value = ["WC-2"]
	assert module.open_claim_of("ISS-1") == "WC-2"
	assert site.frappe.get_all.call_args.kwargs == {
		"filters": {"issue": "ISS-1", "status": ("not in", ("Closed", "Cancelled"))},
		"order_by": "creation desc",
		"limit": 1,
		"pluck": "name",
	}


def test_an_issue_with_no_open_claim_has_none(site):
	site.frappe.get_all.return_value = []
	assert module.open_claim_of("ISS-1") is None
