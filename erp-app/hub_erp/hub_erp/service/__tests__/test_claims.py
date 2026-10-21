# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import claims as module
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
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "formatdate", side_effect=str),
	):
		coverage.resolve.return_value = answer()
		yield mock.Mock(frappe=frappe, coverage=coverage)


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


def test_the_coverage_is_shown_only_to_a_user_who_reads_issues_or_claims(site):
	site.frappe.has_permission.return_value = False
	site.frappe.throw.side_effect = RuntimeError
	with pytest.raises(RuntimeError):
		module.coverage_of("SN-1")
	site.coverage.resolve.assert_not_called()


def test_the_claim_made_from_an_issue_has_the_customer_of_the_unit_when_the_issue_has_none(site):
	issue = SimpleNamespace(
		name="ISS-1",
		serial_no="SN-1",
		item_code="TREADMILL",
		customer=None,
		company="Acme",
		description=None,
		subject="Belt <slips>",
		raised_by="a@example.com",
	)
	site.frappe.get_doc.return_value = issue
	issue.check_permission = mock.Mock()
	site.frappe.db.get_value.return_value = "Customer of the unit"
	new = claim(new=True)
	new.update = lambda values: new.__dict__.update(values)
	site.frappe.new_doc.return_value = new
	with mock.patch.object(module, "escape_html", side_effect=lambda text: text.replace("<", "&lt;")):
		made = module.make_warranty_claim("ISS-1")
	assert made.customer == "Customer of the unit"
	assert made.issue == "ISS-1"
	assert made.complaint == "Belt &lt;slips>"
	site.frappe.db.get_value.assert_called_once_with("Serial No", "SN-1", "customer")
