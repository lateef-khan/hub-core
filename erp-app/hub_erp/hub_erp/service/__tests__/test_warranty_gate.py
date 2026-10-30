# License: MIT
"""The warranty gate of the design (Part 4, "The core change", with A1 and B2): a Covered line must be covered by its
own component's coverage, else the save is refused with the reason in words; the approver's override, with a reason,
lets it through and is said on the claim and its Issue; a free order line must come from an allowed line."""

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import warranty_gate as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.service.types.default_components import DefaultComponents

APPROVER = "Maintenance Manager"
NOW = datetime(2026, 10, 30, 9, 0)
# The design's example: the unit's Motor coverage ended on 1 March 2026.
MOTOR_ENDED = "Motor coverage of SN-123 ended on 2026-03-01. Ask a Maintenance Manager to override."


def part(component, until=None, covered=False, lifetime=False):
	return ComponentAnswer(component=component, covered_until=until, covered=covered, lifetime=lifetime)


def answer(*named):
	by_name = {row.component: row for row in named}
	parts, labor = by_name.get("Parts"), by_name.get("Labor")
	return CoverageAnswer(
		parts_covered_until=parts and parts.covered_until,
		labor_covered_until=labor and labor.covered_until,
		parts_covered=bool(parts and parts.covered),
		labor_covered=bool(labor and labor.covered),
		coverages=("WC-1",),
		named=tuple(named),
	)


# Bought on 1 March 2025: a year of parts and labor, the motor for a year too, and the frame for life.
PARTS_ENDED = answer(
	part("Parts", date(2026, 3, 1)),
	part("Labor", date(2026, 3, 1)),
	part("Motor", date(2026, 3, 1)),
	part("Frame", covered=True, lifetime=True),
)
ALL_COVERED = answer(
	part("Parts", date(2027, 3, 1), covered=True),
	part("Labor", date(2027, 3, 1), covered=True),
	part("Motor", date(2027, 3, 1), covered=True),
)
COMPONENT_OF = {"P-MOTOR": "Motor", "P-FRAME": "Frame"}


class Flags(dict):
	__getattr__ = dict.get

	def __setattr__(self, key, value):
		self[key] = value


class Doc(SimpleNamespace):
	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)

	def update(self, values):
		self.__dict__.update(values)

	def get_doc_before_save(self):
		return self.before


def line(name, item_code, covered=1, action="Add", idx=1):
	return SimpleNamespace(name=name, idx=idx, item_code=item_code, covered=covered, action=action)


def claim(parts=(), before=None, **values):
	return Doc(
		**{
			"name": "SER-WRN-1",
			"serial_no": "SN-123",
			"complaint_date": date(2026, 10, 30),
			"issue": "ISS-1",
			"parts_covered": 0,
			"labor_covered": 0,
			"coverage_override": 0,
			"override_reason": None,
			"override_by": None,
			"override_on": None,
			"parts": list(parts),
			"before": before,
			"flags": Flags(),
			**values,
		}
	)


def throw(message, exc=None):
	raise RuntimeError(message)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "components") as components,
		mock.patch.object(module, "terms") as terms,
		mock.patch.object(module, "settings") as settings,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "formatdate", side_effect=str),
		mock.patch.object(module, "now_datetime", return_value=NOW),
	):
		frappe.throw.side_effect = throw
		frappe.get_roles.return_value = ["Maintenance User"]
		frappe.session.user = "agent@example.com"
		coverage.resolve.return_value = PARTS_ENDED
		components.component_of.side_effect = COMPONENT_OF.get
		terms.default_components.return_value = DefaultComponents(parts="Parts", labor="Labor")
		settings.approver_role.return_value = APPROVER
		yield SimpleNamespace(frappe=frappe, coverage=coverage)


def refused(doc, check=module.check_claim):
	with pytest.raises(RuntimeError) as error:
		check(doc)
	return str(error.value)


def test_a_covered_line_whose_component_has_ended_is_refused_with_the_reason(site):
	assert refused(claim([line("p1", "P-MOTOR")])) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	site.coverage.resolve.assert_called_once_with("SN-123", date(2026, 10, 30))


def test_a_part_of_a_lifetime_component_is_covered_after_parts_has_ended(site):
	module.check_claim(claim([line("p1", "P-FRAME")]))


def test_a_part_in_no_component_is_covered_as_the_default_parts_says(site):
	assert refused(claim([line("p1", "P-SCREW")])) == (
		"Row 1: P-SCREW is Covered. Parts coverage of SN-123 ended on 2026-03-01. "
		"Ask a Maintenance Manager to override."
	)
	site.coverage.resolve.return_value = ALL_COVERED
	module.check_claim(claim([line("p1", "P-SCREW")]))


def test_a_unit_with_no_coverage_of_the_component_says_so(site):
	site.coverage.resolve.return_value = answer(part("Parts", date(2027, 3, 1), covered=True))
	assert refused(claim([line("p1", "P-MOTOR")])) == (
		"Row 1: P-MOTOR is Covered. SN-123 has no Motor coverage. Ask a Maintenance Manager to override."
	)


def test_a_charged_line_and_a_removed_part_are_not_asked_about(site):
	module.check_claim(claim([line("p1", "P-MOTOR", covered=0), line("p2", "P-MOTOR", action="Remove")]))


def test_labor_covered_needs_the_labor_coverage(site):
	assert refused(claim(labor_covered=1)) == (
		"Labor Covered is ticked. Labor coverage of SN-123 ended on 2026-03-01. Ask a Maintenance Manager to override."
	)


def test_a_claim_with_no_unit_covers_nothing(site):
	assert refused(claim([line("p1", "P-FRAME")], serial_no=None)) == (
		"Row 1: P-FRAME is Covered. The claim names no Serial No, so no coverage covers it. "
		"Ask a Maintenance Manager to override."
	)


def test_a_line_saved_before_is_not_asked_again_when_nothing_about_it_changes(site):
	# A delivery that closes the claim saves it: a coverage that ended later does not stop that save.
	saved = claim([line("p1", "P-MOTOR")])
	module.check_claim(claim([line("p1", "P-MOTOR")], before=saved, status="Closed"))


def test_every_line_is_asked_again_when_the_unit_changes(site):
	saved = claim([line("p1", "P-MOTOR")], serial_no="SN-9")
	assert (
		refused(claim([line("p1", "P-MOTOR")], before=saved)) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	)


def test_a_line_newly_ticked_is_asked(site):
	saved = claim([line("p1", "P-MOTOR", covered=0)])
	assert (
		refused(claim([line("p1", "P-MOTOR")], before=saved)) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	)


def test_the_approvers_override_with_a_reason_lets_every_line_through_and_says_who_and_when(site):
	site.frappe.get_roles.return_value = ["Maintenance User", APPROVER]
	site.frappe.session.user = "manager@example.com"
	doc = claim(
		[line("p1", "P-MOTOR")],
		labor_covered=1,
		coverage_override=1,
		override_reason="Goodwill: second fault",
	)

	module.check_claim(doc)

	assert (doc.override_by, doc.override_on, doc.flags.override_given) == ("manager@example.com", NOW, True)
	site.coverage.resolve.assert_not_called()


def test_only_the_approver_role_may_tick_the_override(site):
	doc = claim([line("p1", "P-MOTOR")], coverage_override=1, override_reason="Goodwill")
	assert refused(doc) == "Only a Maintenance Manager can change the Coverage Override."


def test_the_override_needs_a_reason(site):
	site.frappe.get_roles.return_value = [APPROVER]
	assert refused(claim(coverage_override=1, override_reason="  ")) == (
		"Give the Override Reason: why the lines are Covered when the coverage does not cover them."
	)


def test_another_persons_save_keeps_an_override_given_before(site):
	saved = claim(coverage_override=1, override_reason="Goodwill", override_by="manager@example.com")
	doc = claim([line("p1", "P-MOTOR")], before=saved, coverage_override=1, override_reason="Goodwill")
	doc.override_by = "manager@example.com"

	module.check_claim(doc)

	assert doc.override_by == "manager@example.com"
	assert not doc.flags.override_given


def test_taking_the_override_away_clears_it_and_asks_about_every_line_again(site):
	site.frappe.get_roles.return_value = [APPROVER]
	saved = claim([line("p1", "P-MOTOR")], coverage_override=1, override_reason="Goodwill")
	doc = claim(
		[line("p1", "P-MOTOR")], before=saved, override_reason="Goodwill", override_by="manager@example.com"
	)

	assert refused(doc) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	assert (doc.override_reason, doc.override_by, doc.override_on) == (None, None, None)


def test_the_override_is_said_on_the_claim_and_on_its_issue(site):
	doc = claim(override_reason=" Goodwill: second fault ", override_by="manager@example.com")
	doc.flags.override_given = True
	doc.add_comment = mock.Mock()

	module.comment_override(doc)

	note = "Covered by override: Goodwill: second fault - manager@example.com"
	doc.add_comment.assert_called_once_with("Comment", note)
	site.frappe.get_doc.assert_called_once_with("Issue", "ISS-1")
	site.frappe.get_doc.return_value.add_comment.assert_called_once_with("Comment", note)


def test_a_save_that_gave_no_override_says_nothing(site):
	doc = claim()
	doc.add_comment = mock.Mock()
	module.comment_override(doc)
	doc.add_comment.assert_not_called()


def order(*rows):
	return Doc(transaction_date=date(2026, 10, 30), items=list(rows))


def order_line(item_code="P-MOTOR", **values):
	return Doc(**{"idx": 1, "item_code": item_code, "given_under_warranty": 1, **values})


def claim_line(site, covered=1, coverage_override=0):
	site.frappe.db.get_value.side_effect = [
		SimpleNamespace(parent="SER-WRN-1", covered=covered),
		SimpleNamespace(
			serial_no="SN-123", complaint_date=date(2026, 10, 30), coverage_override=coverage_override
		),
	]


def test_a_free_order_line_whose_claim_line_the_coverage_does_not_cover_is_refused(site):
	claim_line(site)
	assert refused(order(order_line(warranty_claim_part="p1")), module.check_order) == (
		f"Row 1: P-MOTOR is Given Under Warranty, but {MOTOR_ENDED}"
	)


def test_a_free_order_line_from_a_covered_claim_line_passes(site):
	claim_line(site)
	module.check_order(order(order_line("P-FRAME", warranty_claim_part="p1")))


def test_a_free_order_line_of_a_claim_with_an_override_passes(site):
	claim_line(site, coverage_override=1)
	module.check_order(order(order_line(warranty_claim_part="p1")))


def test_a_free_order_line_whose_claim_line_is_charged_is_refused(site):
	claim_line(site, covered=0)
	assert refused(order(order_line(warranty_claim_part="p1")), module.check_order) == (
		"Row 1: P-MOTOR is Given Under Warranty, but its line on SER-WRN-1 is not Covered."
	)


def test_a_free_order_line_from_nowhere_is_refused(site):
	assert refused(order(order_line()), module.check_order) == (
		"Row 1: P-MOTOR is Given Under Warranty, but it comes from no Warranty Claim line and no RMA line."
	)


def test_a_charged_order_line_is_not_asked_about(site):
	module.check_order(order(order_line(given_under_warranty=0)))


def test_a_free_rma_replacement_needs_the_old_units_parts_covered_on_the_orders_day(site):
	site.frappe.db.get_value.return_value = "SN-123"
	assert refused(order(order_line("T-85", rma_item="r1")), module.check_order) == (
		"Row 1: T-85 is Given Under Warranty, but Parts coverage of SN-123 ended on 2026-03-01."
	)
	site.coverage.resolve.assert_called_with("SN-123", date(2026, 10, 30))
	site.coverage.resolve.return_value = ALL_COVERED
	module.check_order(order(order_line("T-85", rma_item="r1")))
