# License: MIT
"""The warranty gate of the design (Part 4, "The core change", with A1): a Covered line must be covered by its Item's
component (the component that lists it, else Support Settings' Component for unlisted parts), or by a whole-unit
coverage, else the save is refused with the reason in words; the approver's override, with a reason, lets it through and
is said on the claim and its Issue; a free order line must come from an allowed line."""

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import warranty_gate as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer

APPROVER = "Maintenance Manager"
NOW = datetime(2026, 10, 30, 9, 0)
# The design's example: the unit's Motor coverage ended on 1 March 2026.
MOTOR_ENDED = "Motor coverage of SN-123 ended on 2026-03-01. Ask a Maintenance Manager to override."


def part(component, until=None, covered=False, lifetime=False):
	return ComponentAnswer(component=component, covered_until=until, covered=covered, lifetime=lifetime)


def answer(*components):
	return CoverageAnswer(coverages=("WC-1",), components=tuple(components))


# Bought on 1 March 2025: the motor for a year (ended), the frame for life, the screen for two years.
SOME_ENDED = answer(
	part("Motor", date(2026, 3, 1)),
	part("Frame", covered=True, lifetime=True),
	part("Screen", date(2027, 3, 1), covered=True),
)
ALL_COVERED = answer(
	part("Motor", date(2027, 3, 1), covered=True),
	part("Screen", date(2027, 3, 1), covered=True),
)
ALL_ENDED = answer(part("Motor", date(2026, 3, 1)), part("Screen", date(2026, 3, 1)))
# A coverage with no named component covers the whole unit.
WHOLE_UNIT = answer(part(None, date(2027, 3, 1), covered=True))
WHOLE_UNIT_ENDED = answer(part(None, date(2026, 3, 1)))
COMPONENT_OF = {"P-MOTOR": "Motor", "P-FRAME": "Frame", "P-SCREEN": "Screen", "LABOR-HR": "Service"}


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


def line(name, item_code, covered=1, action="Add", idx=1, override_covered=0, qty=1):
	return Doc(
		name=name,
		idx=idx,
		item_code=item_code,
		qty=qty,
		covered=covered,
		action=action,
		override_covered=override_covered,
	)


def claim(parts=(), before=None, **values):
	return Doc(
		**{
			"name": "SER-WRN-1",
			"serial_no": "SN-123",
			"complaint_date": date(2026, 10, 30),
			"issue": "ISS-1",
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
		mock.patch("hub_erp.service.components.component_of") as component_of,
		mock.patch.object(module, "settings") as settings,
		mock.patch("hub_erp.service.components.settings", settings),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "formatdate", side_effect=str),
		mock.patch.object(module, "now_datetime", return_value=NOW),
		mock.patch.object(module, "getdate", side_effect=lambda value: value),
	):
		frappe.throw.side_effect = throw
		frappe.get_roles.return_value = ["Maintenance User"]
		frappe.session.user = "agent@example.com"
		coverage.resolve.return_value = SOME_ENDED
		component_of.side_effect = COMPONENT_OF.get
		settings.approver_role.return_value = APPROVER
		settings.unlisted_parts_component.return_value = None
		settings.free_replacement_component.return_value = None
		yield SimpleNamespace(frappe=frappe, coverage=coverage, settings=settings)


def refused(doc, check=module.check_claim):
	with pytest.raises(RuntimeError) as error:
		check(doc)
	return str(error.value)


def test_a_covered_line_whose_component_has_ended_is_refused_with_the_reason(site):
	assert refused(claim([line("p1", "P-MOTOR")])) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	site.coverage.resolve.assert_called_once_with("SN-123", date(2026, 10, 30))


def test_a_part_of_a_lifetime_component_is_covered_after_parts_has_ended(site):
	module.check_claim(claim([line("p1", "P-FRAME")]))


def test_a_part_in_no_component_is_covered_by_the_component_for_unlisted_parts(site):
	site.settings.unlisted_parts_component.return_value = "Screen"
	module.check_claim(claim([line("p1", "P-SCREW")]))
	site.settings.unlisted_parts_component.return_value = "Motor"
	assert refused(claim([line("p1", "P-SCREW")])) == f"Row 1: P-SCREW is Covered. {MOTOR_ENDED}"


def test_a_part_in_no_component_is_not_covered_when_no_component_is_set_for_unlisted_parts(site):
	site.coverage.resolve.return_value = ALL_COVERED
	assert refused(claim([line("p1", "P-SCREW")])) == (
		"Row 1: P-SCREW is Covered. No Warranty Component covers this Item. "
		"Set the Component for Unlisted Parts in Support Settings. Ask a Maintenance Manager to override."
	)


def test_a_part_whose_component_the_units_coverage_does_not_name_is_not_covered(site):
	site.coverage.resolve.return_value = answer(part("Screen", date(2027, 3, 1), covered=True))
	assert refused(claim([line("p1", "P-MOTOR")])) == (
		"Row 1: P-MOTOR is Covered. SN-123 has no Motor coverage. Ask a Maintenance Manager to override."
	)


def test_a_whole_unit_coverage_covers_every_part_until_it_ends(site):
	site.coverage.resolve.return_value = WHOLE_UNIT
	module.check_claim(claim([line("p1", "P-MOTOR"), line("p2", "P-SCREW", idx=2)]))
	site.coverage.resolve.return_value = WHOLE_UNIT_ENDED
	assert refused(claim([line("p1", "P-MOTOR")])) == (
		"Row 1: P-MOTOR is Covered. SN-123 has no Motor coverage. Ask a Maintenance Manager to override."
	)


def test_a_charged_line_and_a_removed_part_are_not_asked_about(site):
	module.check_claim(claim([line("p1", "P-MOTOR", covered=0), line("p2", "P-MOTOR", action="Remove")]))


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


def test_a_removed_part_changed_to_an_added_part_is_asked(site):
	saved = claim([line("p1", "P-MOTOR", action="Remove")])
	assert (
		refused(claim([line("p1", "P-MOTOR")], before=saved)) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	)


def test_the_approvers_override_with_a_reason_covers_the_lines_ticked_then_and_says_who_and_when(site):
	site.frappe.get_roles.return_value = ["Maintenance User", APPROVER]
	site.frappe.session.user = "manager@example.com"
	doc = claim(
		[line("p1", "P-MOTOR"), line("p2", "P-SCREW", covered=0, idx=2)],
		coverage_override=1,
		override_reason="Goodwill: second fault",
	)

	module.check_claim(doc)

	assert (doc.override_by, doc.override_on, doc.flags.override_given) == ("manager@example.com", NOW, True)
	assert [row.override_covered for row in doc.parts] == [1, 0]
	site.coverage.resolve.assert_not_called()


def test_only_the_approver_role_may_tick_the_override(site):
	doc = claim([line("p1", "P-MOTOR")], coverage_override=1, override_reason="Goodwill")
	assert refused(doc) == "Only a Maintenance Manager can change the Coverage Override."


def test_the_override_needs_a_reason(site):
	site.frappe.get_roles.return_value = [APPROVER]
	assert refused(claim(coverage_override=1, override_reason="  ")) == (
		"Give the Override Reason: why the lines are Covered when the coverage does not cover them."
	)


def overridden(parts=(), **values):
	return claim(
		parts,
		coverage_override=1,
		override_reason="Goodwill",
		override_by="manager@example.com",
		**values,
	)


def test_another_persons_save_keeps_an_override_given_before(site):
	saved = overridden([line("p1", "P-MOTOR", override_covered=1)])
	doc = overridden([line("p1", "P-MOTOR", override_covered=1)], before=saved)

	module.check_claim(doc)

	assert doc.override_by == "manager@example.com"
	assert doc.parts[0].override_covered == 1
	assert not doc.flags.override_given


def test_a_line_another_person_adds_to_an_overridden_claim_is_asked(site):
	# A1: the approver approves; a line added after the approver's save is not theirs, whatever it says.
	saved = overridden([line("p1", "P-MOTOR", override_covered=1)])
	doc = overridden(
		[line("p1", "P-MOTOR", override_covered=1), line("p2", "P-MOTOR", idx=2, override_covered=1)],
		before=saved,
	)
	assert refused(doc) == f"Row 2: P-MOTOR is Covered. {MOTOR_ENDED}"


def test_a_line_another_person_ticks_or_changes_on_an_overridden_claim_is_asked(site):
	saved = overridden([line("p1", "P-FRAME", override_covered=1), line("p2", "P-MOTOR", covered=0, idx=2)])
	ticked = overridden(
		[line("p1", "P-FRAME", override_covered=1), line("p2", "P-MOTOR", idx=2)], before=saved
	)
	assert refused(ticked) == f"Row 2: P-MOTOR is Covered. {MOTOR_ENDED}"
	changed = overridden([line("p1", "P-MOTOR", override_covered=1)], before=saved)
	assert refused(changed) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"


def test_a_qty_another_person_raises_on_an_overridden_line_is_asked_and_a_lower_one_is_kept(site):
	# Decision (b): more free parts need the approver; fewer do not.
	saved = overridden([line("p1", "P-MOTOR", override_covered=1, qty=2)])
	raised = overridden([line("p1", "P-MOTOR", override_covered=1, qty=5)], before=saved)
	assert refused(raised) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	lowered = overridden([line("p1", "P-MOTOR", override_covered=1, qty=1)], before=saved)
	module.check_claim(lowered)
	assert lowered.parts[0].override_covered == 1


def test_another_person_changing_the_unit_or_issue_date_asks_every_overridden_line_again(site):
	# The override was given for one unit on one day: on another, the new coverage decides.
	saved = overridden([line("p1", "P-MOTOR", override_covered=1)])
	unit = overridden([line("p1", "P-MOTOR", override_covered=1)], before=saved, serial_no="SN-999")
	assert refused(unit) == (
		"Row 1: P-MOTOR is Covered. Motor coverage of SN-999 ended on 2026-03-01. "
		"Ask a Maintenance Manager to override."
	)
	day = overridden(
		[line("p1", "P-MOTOR", override_covered=1)],
		before=overridden([line("p1", "P-MOTOR", override_covered=1)]),
		complaint_date=date(2026, 11, 2),
	)
	assert refused(day) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	assert day.parts[0].override_covered == 0


def test_the_approver_covers_a_later_line_by_saving_again(site):
	site.frappe.get_roles.return_value = [APPROVER]
	saved = overridden([line("p1", "P-MOTOR", override_covered=1)])
	doc = overridden([line("p1", "P-MOTOR", override_covered=1), line("p2", "P-MOTOR", idx=2)], before=saved)

	module.check_claim(doc)

	assert [row.override_covered for row in doc.parts] == [1, 1]
	assert not doc.flags.override_given


def test_taking_the_override_away_clears_it_and_asks_about_every_line_again(site):
	site.frappe.get_roles.return_value = [APPROVER]
	saved = claim(
		[line("p1", "P-MOTOR", override_covered=1)], coverage_override=1, override_reason="Goodwill"
	)
	doc = claim(
		[line("p1", "P-MOTOR", override_covered=1)],
		before=saved,
		override_reason="Goodwill",
		override_by="manager@example.com",
	)

	assert refused(doc) == f"Row 1: P-MOTOR is Covered. {MOTOR_ENDED}"
	assert (doc.override_reason, doc.override_by, doc.override_on) == (None, None, None)
	assert doc.parts[0].override_covered == 0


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


def claim_line(site, covered=1, coverage_override=0, override_covered=0):
	site.frappe.db.get_value.side_effect = [
		SimpleNamespace(parent="SER-WRN-1", covered=covered, override_covered=override_covered),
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


def test_a_free_order_line_the_claims_override_covers_passes(site):
	claim_line(site, coverage_override=1, override_covered=1)
	module.check_order(order(order_line(warranty_claim_part="p1")))


def test_a_free_order_line_the_claims_override_does_not_cover_is_refused(site):
	claim_line(site, coverage_override=1)
	assert refused(order(order_line(warranty_claim_part="p1")), module.check_order) == (
		f"Row 1: P-MOTOR is Given Under Warranty, but {MOTOR_ENDED}"
	)


def test_a_free_order_line_whose_claim_line_is_charged_is_refused(site):
	claim_line(site, covered=0)
	assert refused(order(order_line(warranty_claim_part="p1")), module.check_order) == (
		"Row 1: P-MOTOR is Given Under Warranty, but its line on SER-WRN-1 is not Covered."
	)


def test_a_free_order_line_from_nowhere_is_refused(site):
	site.frappe.db.get_value.return_value = None
	assert refused(order(order_line(name="so-1")), module.check_order) == (
		"Row 1: P-MOTOR is Given Under Warranty, but it comes from no Warranty Claim line and no RMA line."
	)


def test_a_charged_order_line_is_not_asked_about(site):
	module.check_order(order(order_line(given_under_warranty=0)))


def test_a_free_rma_replacement_needs_the_free_replacement_component_to_cover_the_old_unit_on_the_orders_day(
	site,
):
	site.settings.free_replacement_component.return_value = "Motor"
	site.frappe.db.get_value.return_value = "SN-123"
	assert refused(order(order_line("T-85", rma_item="r1")), module.check_order) == (
		"Row 1: T-85 is Given Under Warranty, but Motor coverage of SN-123 ended on 2026-03-01."
	)
	site.coverage.resolve.assert_called_with("SN-123", date(2026, 10, 30))
	site.coverage.resolve.return_value = ALL_COVERED
	module.check_order(order(order_line("T-85", rma_item="r1")))


def test_a_free_rma_replacement_with_no_component_set_needs_any_component_to_cover_the_old_unit(site):
	site.frappe.db.get_value.return_value = "SN-123"
	module.check_order(order(order_line("T-85", rma_item="r1")))
	site.coverage.resolve.return_value = ALL_ENDED
	with pytest.raises(RuntimeError) as error:
		module.check_order(order(order_line("T-85", rma_item="r1")))
	assert str(error.value).startswith("Row 1: T-85 is Given Under Warranty, but ")


def test_a_free_replacement_made_before_the_order_line_kept_its_rma_line_is_found_from_the_rma(site):
	# An RMA line names the order line it made (RMA Item.sales_order_item): the order needs no change to pass.
	site.settings.free_replacement_component.return_value = "Motor"
	site.coverage.resolve.return_value = ALL_COVERED
	site.frappe.db.get_value.side_effect = ["r1", "SN-123"]
	module.check_order(order(order_line("T-85", name="so-1")))
	assert site.frappe.db.get_value.call_args_list == [
		mock.call("RMA Item", {"sales_order_item": "so-1"}, "name"),
		mock.call("RMA Item", "r1", "serial_no"),
	]
	site.coverage.resolve.return_value = SOME_ENDED
	site.frappe.db.get_value.side_effect = ["r1", "SN-123"]
	assert refused(order(order_line("T-85", name="so-1")), module.check_order) == (
		"Row 1: T-85 is Given Under Warranty, but Motor coverage of SN-123 ended on 2026-03-01."
	)


def test_replacement_covered_follows_the_free_replacement_component(site):
	site.settings.free_replacement_component.return_value = "Screen"
	assert module.replacement_covered("SN-123", date(2026, 10, 30))
	site.settings.free_replacement_component.return_value = "Motor"
	assert not module.replacement_covered("SN-123", date(2026, 10, 30))
	assert not module.replacement_covered(None)


def labor_site(site, serial_no="SN-123", overriding=0, labor_item="LABOR-HR"):
	site.frappe.db.get_value.return_value = (serial_no, date(2026, 10, 30), overriding)
	site.frappe.db.get_single_value.return_value = labor_item


def test_the_visit_time_is_free_when_the_labor_items_component_covers_the_claim_date(site):
	labor_site(site)
	site.coverage.resolve.return_value = answer(part("Service", date(2027, 3, 1), covered=True))
	assert module.labor_covered("SER-WRN-1")
	site.coverage.resolve.assert_called_once_with("SN-123", date(2026, 10, 30))
	site.coverage.resolve.return_value = answer(part("Service", date(2026, 3, 1)))
	assert not module.labor_covered("SER-WRN-1")


def test_the_visit_time_is_not_free_when_the_labor_items_component_is_not_named_by_the_coverage(site):
	labor_site(site)
	assert not module.labor_covered("SER-WRN-1")


def test_a_labor_item_in_no_component_is_covered_by_the_component_for_unlisted_parts(site):
	labor_site(site, labor_item="LABOR-OTHER")
	assert not module.labor_covered("SER-WRN-1")
	site.settings.unlisted_parts_component.return_value = "Screen"
	assert module.labor_covered("SER-WRN-1")


def test_the_visit_time_is_free_on_a_claim_with_the_override(site):
	labor_site(site, overriding=1, labor_item=None)
	site.coverage.resolve.return_value = ALL_ENDED
	assert module.labor_covered("SER-WRN-1")


def test_the_visit_time_is_not_free_with_no_labor_item_or_no_unit(site):
	site.coverage.resolve.return_value = WHOLE_UNIT
	labor_site(site, labor_item=None)
	assert not module.labor_covered("SER-WRN-1")
	labor_site(site, serial_no=None)
	assert not module.labor_covered("SER-WRN-1")


def test_a_whole_unit_coverage_makes_the_visit_time_free(site):
	labor_site(site)
	site.coverage.resolve.return_value = WHOLE_UNIT
	assert module.labor_covered("SER-WRN-1")
