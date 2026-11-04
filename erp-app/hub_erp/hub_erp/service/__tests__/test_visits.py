# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import visits as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "claims") as claims,
		mock.patch.object(module, "field_service_project", return_value="Field service"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "now_datetime", return_value=datetime(2026, 10, 21, 10, 0)),
		mock.patch.object(module, "today", return_value="2026-10-21"),
		mock.patch.object(
			module,
			"getdate",
			side_effect=lambda value: date.fromisoformat(str(value)) if value else date(2026, 10, 21),
		),
	):
		frappe.session.user = "tech@example.com"
		frappe.throw.side_effect = RuntimeError
		frappe.get_all.return_value = []
		frappe.claims = claims
		yield frappe


class Record(SimpleNamespace):
	"""A document as a hook sees it."""

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)

	def is_new(self):
		return getattr(self, "new", False)

	def update(self, values):
		self.__dict__.update(values)


def task(**values):
	return Record(
		**{
			"status": "Open",
			"completion_status": None,
			"work_done": None,
			"completed_by": None,
			"completed_on": None,
			"warranty_claim": "SER-WRN-1",
			"maintenance_schedule_detail": None,
			**values,
		}
	)


def written(site):
	"""The values the hook wrote with `frappe.db.set_value`, or none."""
	if not site.db.set_value.called:
		return None
	return site.db.set_value.call_args.args[2]


def claim_is(site, status):
	site.db.get_value.return_value = status


def test_a_visit_that_is_working_puts_the_claim_in_progress(site):
	claim_is(site, "Open")
	module.update_claim(task(status="Working"))
	assert written(site) == {"status": "Work In Progress"}


def test_a_partly_completed_visit_keeps_the_claim_in_progress(site):
	claim_is(site, "Open")
	module.update_claim(task(status="Completed", completion_status="Partially Completed"))
	assert written(site) == {"status": "Work In Progress"}


def test_a_fully_completed_visit_closes_the_claim_with_its_date_user_and_work_done(site):
	claim_is(site, "Work In Progress")
	module.update_claim(
		task(status="Completed", completion_status="Fully Completed", work_done="Belt replaced")
	)
	assert written(site) == {
		"status": "Closed",
		"resolution_date": datetime(2026, 10, 21, 10, 0),
		"resolved_by": "tech@example.com",
		"resolution_details": "Belt replaced",
	}


def test_a_fully_completed_visit_tells_the_issue_its_claim_is_closed(site):
	claim_is(site, "Work In Progress")
	module.update_claim(task(status="Completed", completion_status="Fully Completed"))
	site.claims.resolve_issue_of.assert_called_once_with("SER-WRN-1")


def test_a_visit_on_a_claim_that_is_already_closed_leaves_a_reopened_issue_alone(site):
	claim_is(site, "Closed")
	site.get_all.return_value = ["TASK-1"]
	module.update_claim(task(name="TASK-1", status="Completed", completion_status="Fully Completed"))
	site.claims.resolve_issue_of.assert_not_called()


def test_a_visit_that_finished_last_writes_its_resolution_on_a_claim_already_closed(site):
	claim_is(site, "Closed")
	site.get_all.return_value = ["TASK-1"]

	module.update_claim(
		task(
			name="TASK-1", status="Completed", completion_status="Fully Completed", work_done="Belt replaced"
		)
	)

	assert written(site)["resolution_details"] == "Belt replaced"


@pytest.mark.parametrize(
	("completion_status", "claim_status"),
	[("Partially Completed", "Closed"), ("Fully Completed", "Work In Progress")],
	ids=["partial after a later full", "full after a later partial"],
)
def test_a_visit_approved_after_a_later_finished_one_leaves_the_claim_as_the_later_one_set_it(
	site, completion_status, claim_status
):
	"""TASK-2 finished Nov 3, after TASK-1 finished Nov 1. TASK-2 was approved first and set the claim; TASK-1 is approved on
	Nov 4 and must not change it."""
	claim_is(site, claim_status)
	site.get_all.return_value = ["TASK-2"]

	module.update_claim(task(name="TASK-1", status="Completed", completion_status=completion_status))

	site.db.set_value.assert_not_called()
	site.claims.resolve_issue_of.assert_not_called()


def test_a_visit_that_finished_before_the_closing_one_but_was_approved_after_it_leaves_the_resolution(site):
	"""TASK-1 finished Nov 1 and waited for review; TASK-2 was Fully Completed Nov 3 and closed the claim; TASK-1 is approved
	on Nov 4."""
	claim_is(site, "Closed")
	site.get_all.return_value = ["TASK-2"]

	module.update_claim(
		task(name="TASK-1", status="Completed", completion_status="Fully Completed", work_done="Belt checked")
	)

	site.db.set_value.assert_not_called()


@pytest.mark.parametrize(
	"values", [{"status": "Working"}, {"status": "Completed", "completion_status": "Partially Completed"}]
)
def test_a_visit_that_leaves_the_claim_open_does_not_touch_the_issue(site, values):
	claim_is(site, "Open")
	module.update_claim(task(**values))
	site.claims.resolve_issue_of.assert_not_called()


def test_the_user_who_completed_the_visit_resolves_the_claim(site):
	claim_is(site, "Open")
	module.update_claim(
		task(status="Completed", completion_status="Fully Completed", completed_by="lead@example.com")
	)
	assert written(site)["resolved_by"] == "lead@example.com"


@pytest.mark.parametrize("status", ["Open", "Cancelled", "Pending Review", "Overdue"])
def test_other_statuses_leave_the_claim_alone(site, status):
	module.update_claim(task(status=status))
	site.db.set_value.assert_not_called()


def test_a_cancelled_claim_is_not_reopened_by_a_visit(site):
	claim_is(site, "Cancelled")
	module.update_claim(task(status="Working"))
	site.db.set_value.assert_not_called()


def undone(was="Fully Completed", finished=date(2026, 11, 4)):
	"""A contractor's visit whose approval the office undid: Completed on `finished` before the save, Pending Review now."""
	visit = task(status="Pending Review", completion_status=was, creation=datetime(2026, 11, 1, 9, 0))
	visit.get_doc_before_save = lambda: task(status="Completed", completion_status=was, completed_on=finished)
	return visit


def closed_with(site, other=None):
	"""The claim is Closed. `other`: the day its other Fully Completed visit, TASK-2 (made Oct 20), finished; None, it has none."""
	site.get_all.return_value = ["TASK-2"] if other else []
	site.db.get_value.side_effect = lambda doctype, name, field: (
		"Closed" if doctype == "Warranty Claim" else (other, datetime(2026, 10, 20, 9, 0))
	)


REOPENED = {
	"status": "Work In Progress",
	"resolution_date": None,
	"resolved_by": None,
	"resolution_details": None,
}


def test_a_closed_claim_whose_approval_is_undone_is_reopened_and_loses_its_resolution(site):
	closed_with(site)

	module.update_claim(undone())

	assert written(site) == REOPENED


def test_undoing_the_approval_that_closed_the_claim_after_an_older_full_visit_reopens_it(site):
	closed_with(site, other=date(2026, 11, 2))

	module.update_claim(undone(finished=date(2026, 11, 4)))

	assert written(site) == REOPENED


def test_undoing_an_approval_leaves_a_claim_a_later_fully_completed_visit_closed(site):
	closed_with(site, other=date(2026, 11, 3))

	module.update_claim(undone(finished=date(2026, 11, 1)))

	site.db.set_value.assert_not_called()


def test_undoing_a_partly_completed_approval_leaves_the_claim_another_visit_closed(site):
	closed_with(site, other=date(2026, 11, 3))

	module.update_claim(undone(was="Partially Completed"))

	site.db.set_value.assert_not_called()


def test_a_closed_claim_whose_visit_goes_back_to_working_loses_its_resolution(site):
	claim_is(site, "Closed")
	module.update_claim(task(status="Working"))
	assert written(site) == {
		"status": "Work In Progress",
		"resolution_date": None,
		"resolved_by": None,
		"resolution_details": None,
	}


def test_a_completed_visit_marks_its_schedule_row_with_the_completion_and_the_day(site):
	module.update_schedule_row(
		task(
			status="Completed",
			completion_status="Fully Completed",
			completed_on=date(2026, 10, 20),
			maintenance_schedule_detail="ROW-1",
		)
	)
	assert site.db.set_value.call_args.args[:2] == ("Maintenance Schedule Detail", "ROW-1")
	assert written(site) == {"completion_status": "Fully Completed", "actual_date": date(2026, 10, 20)}


def test_a_visit_that_leaves_completed_puts_its_schedule_row_back_to_pending(site):
	saved = task(status="Cancelled", maintenance_schedule_detail="ROW-1")
	saved.get_doc_before_save = lambda: task(status="Completed", maintenance_schedule_detail="ROW-1")
	module.update_schedule_row(saved)
	assert written(site) == {"completion_status": "Pending", "actual_date": None}


@pytest.mark.parametrize("before", [None, "Open", "Working"])
def test_a_visit_that_never_completed_leaves_its_schedule_row_alone(site, before):
	saved = task(status="Cancelled", maintenance_schedule_detail="ROW-1")
	saved.get_doc_before_save = lambda: before and task(status=before, maintenance_schedule_detail="ROW-1")
	module.update_schedule_row(saved)
	site.db.set_value.assert_not_called()


def test_a_save_that_changes_nothing_the_visit_moves_does_not_write(site):
	saved = task(status="Working")
	saved.get_doc_before_save = lambda: task(status="Working", subject="Other")
	module.on_task_update(saved)
	site.db.set_value.assert_not_called()


def corrected(completion_status, warranty_claim="SER-WRN-1", **edit):
	fields = {
		"name": "TASK-1",
		"warranty_claim": warranty_claim,
		"status": "Completed",
		"completion_status": completion_status,
		"work_done": None,
		"completed_on": date(2026, 10, 21),
		"maintenance_schedule_detail": "ROW-1",
	}
	saved = task(**{**fields, **edit})
	saved.get_doc_before_save = lambda: task(**fields)
	return saved


@pytest.mark.parametrize(
	("completion_status", "closed_by"),
	[("Partially Completed", "TASK-1"), ("Fully Completed", "TASK-2")],
)
def test_work_done_typed_on_a_visit_that_did_not_close_the_claim_moves_nothing(
	site, completion_status, closed_by
):
	claim_is(site, "Closed")
	site.get_all.return_value = [closed_by]
	module.on_task_update(corrected(completion_status, work_done="Typo fixed"))
	site.db.set_value.assert_not_called()


def test_work_done_typed_after_the_closing_visit_completed_reaches_the_claim(site):
	claim_is(site, "Closed")
	site.get_all.return_value = ["TASK-1"]
	module.on_task_update(corrected("Fully Completed", work_done="Belt replaced"))
	site.db.set_value.assert_called_once_with(
		"Warranty Claim", "SER-WRN-1", "resolution_details", "Belt replaced"
	)


def test_work_done_typed_after_completing_leaves_a_claim_that_is_open_again_alone(site):
	claim_is(site, "Work In Progress")
	site.get_all.return_value = ["TASK-1"]
	module.on_task_update(corrected("Fully Completed", work_done="Belt replaced"))
	site.db.set_value.assert_not_called()


def test_a_saved_completed_on_that_reads_back_as_a_date_is_not_a_correction(site):
	saved = corrected("Fully Completed", warranty_claim=None, completed_on="2026-10-21")
	module.on_task_update(saved)
	site.db.set_value.assert_not_called()


def test_completed_on_corrected_on_a_planned_visit_moves_its_row_date_only(site):
	saved = corrected("Fully Completed", warranty_claim=None, completed_on=date(2026, 10, 20))
	module.on_task_update(saved)
	site.db.set_value.assert_called_once_with(
		"Maintenance Schedule Detail", "ROW-1", "actual_date", date(2026, 10, 20)
	)


def test_a_save_that_changes_the_status_moves_the_claim_and_the_row(site):
	claim_is(site, "Open")
	saved = task(status="Completed", completion_status="Fully Completed", maintenance_schedule_detail="ROW-1")
	saved.get_doc_before_save = lambda: task(status="Open", maintenance_schedule_detail="ROW-1")
	module.on_task_update(saved)
	assert [call.args[0] for call in site.db.set_value.call_args_list] == [
		"Warranty Claim",
		"Maintenance Schedule Detail",
	]


def claim(status, before="Open"):
	doc = Record(name="SER-WRN-1", status=status)
	doc.get_doc_before_save = lambda: before and Record(name="SER-WRN-1", status=before)
	return doc


def test_a_claim_with_an_open_task_cannot_be_cancelled(site):
	site.get_all.return_value = ["TASK-1", "TASK-2"]
	with pytest.raises(RuntimeError):
		module.refuse_cancel_with_open_task(claim("Cancelled"))
	assert "TASK-1, TASK-2" in site.throw.call_args.args[0].format("TASK-1, TASK-2")


def test_a_claim_that_stays_open_or_has_no_open_task_may_be_saved(site):
	module.refuse_cancel_with_open_task(claim("Open"))
	site.get_all.return_value = []
	module.refuse_cancel_with_open_task(claim("Cancelled"))
	site.throw.assert_not_called()


def test_a_claim_that_is_already_cancelled_may_be_saved_with_an_open_task(site):
	site.get_all.return_value = ["TASK-1"]
	module.refuse_cancel_with_open_task(claim("Cancelled", before="Cancelled"))
	site.throw.assert_not_called()


def time_log(task_name, is_new=True, is_billable=0):
	return Record(task=task_name, new=is_new, is_billable=is_billable)


def sheet(*rows):
	return Record(time_logs=list(rows))


def claim_labor(site, monkeypatch, covered):
	"""The Task names a claim, and the gate says whether the claim's visit time is covered."""
	site.db.get_value.side_effect = lambda doctype, name, field: "SER-WRN-1"
	monkeypatch.setattr(module.warranty_gate, "labor_covered", lambda claim: bool(covered))


def test_a_new_row_on_a_claim_whose_labor_is_covered_is_not_billable(site, monkeypatch):
	claim_labor(site, monkeypatch, 1)
	row = time_log("TASK-1", is_billable=1)
	module.default_billable(sheet(row))
	assert row.is_billable == 0


def test_a_new_row_on_a_claim_whose_labor_is_not_covered_is_billable(site, monkeypatch):
	claim_labor(site, monkeypatch, 0)
	row = time_log("TASK-1")
	module.default_billable(sheet(row))
	assert row.is_billable == 1


def test_a_saved_row_keeps_what_the_person_set(site, monkeypatch):
	claim_labor(site, monkeypatch, 0)
	row = time_log("TASK-1", is_new=False)
	module.default_billable(sheet(row))
	assert row.is_billable == 0


def test_a_row_on_a_task_with_no_claim_keeps_erpnexts_default(site):
	site.db.get_value.return_value = None
	row = time_log("TASK-9")
	module.default_billable(sheet(row, time_log(None)))
	assert row.is_billable == 0


def test_a_part_row_must_name_a_visit_of_this_claim(site):
	site.db.get_value.return_value = "SER-WRN-1"
	claim = Record(name="SER-WRN-1", parts=[Record(idx=1, task="TASK-1"), Record(idx=2, task=None)])
	module.check_part_visits(claim)
	site.db.get_value.return_value = "SER-WRN-2"
	with pytest.raises(RuntimeError):
		module.check_part_visits(claim)


def test_the_task_made_from_a_claim_carries_its_customer_address_unit_and_text(site):
	claim = Record(
		name="SER-WRN-1",
		status="Open",
		company="Acme",
		complaint="Belt slips",
		customer="Customer",
		customer_address="Home",
		serial_no="SN-1",
		item_code="TREADMILL",
		territory="North",
		issue="ISS-1",
	)
	site.get_doc.return_value = claim
	claim.check_permission = mock.Mock()
	site.new_doc.return_value = Record()
	made = module.make_task("SER-WRN-1")
	site.db.get_value.assert_not_called()  # the claim has both, so the customer is not asked
	assert (made.warranty_claim, made.project, made.customer, made.service_address) == (
		"SER-WRN-1",
		"Field service",
		"Customer",
		"Home",
	)
	assert (made.serial_no, made.item_code, made.territory, made.issue) == (
		"SN-1",
		"TREADMILL",
		"North",
		"ISS-1",
	)
	assert made.description == "Belt slips"


@pytest.mark.parametrize(("status", "made"), [("Cancelled", False), ("Closed", True)])
def test_only_a_cancelled_claim_makes_no_task(site, status, made):
	claim = Record(
		name="SER-WRN-1",
		status=status,
		complaint=None,
		company="Acme",
		customer="Customer",
		customer_address=None,
		serial_no=None,
		item_code=None,
		territory=None,
	)
	claim.check_permission = mock.Mock()
	site.get_doc.return_value = claim
	site.new_doc.return_value = Record()
	site.db.get_value.return_value = (None, None)
	if made:
		assert module.make_task("SER-WRN-1").warranty_claim == "SER-WRN-1"
	else:
		with pytest.raises(RuntimeError):
			module.make_task("SER-WRN-1")


def test_a_claim_with_no_address_or_territory_gives_the_visit_the_customers_primary_ones(site):
	claim = Record(
		name="SER-WRN-1",
		status="Open",
		company="Acme",
		complaint="Belt slips",
		customer="Customer",
		customer_address=None,
		serial_no="SN-1",
		item_code="TREADMILL",
		territory=None,
	)
	claim.check_permission = mock.Mock()
	site.get_doc.return_value = claim
	site.new_doc.return_value = Record()
	site.db.get_value.return_value = ("Customer-Billing", "South")
	made = module.make_task("SER-WRN-1")
	site.db.get_value.assert_called_once_with(
		"Customer", "Customer", ["customer_primary_address", "territory"]
	)
	assert (made.service_address, made.territory) == ("Customer-Billing", "South")


@pytest.mark.parametrize(
	("given", "primary", "expected"),
	[
		(("Home", "North"), ("Billing", "South"), ("Home", "North")),
		((None, "North"), ("Billing", "South"), ("Billing", "North")),
		(("Home", None), ("Billing", "South"), ("Home", "South")),
		((None, None), None, (None, None)),
	],
)
def test_the_place_of_a_visit_is_the_claims_own_and_then_the_customers(site, given, primary, expected):
	site.db.get_value.return_value = primary
	assert module.customer_place("Customer", *given) == expected


def test_a_visit_with_no_customer_has_only_the_place_it_was_given(site):
	assert module.customer_place(None, None, "North") == (None, "North")
	site.db.get_value.assert_not_called()


def schedule(**row):
	detail = Record(
		**{
			"name": "ROW-1",
			"idx": 1,
			"item_code": "TREADMILL",
			"item_name": "Treadmill",
			"serial_no": "SN-1",
			"scheduled_date": date(2026, 11, 1),
			"completion_status": "Pending",
			**row,
		}
	)
	doc = Record(
		name="MAT-MSH-1",
		docstatus=1,
		company="Acme",
		customer="Customer",
		customer_address="Home",
		territory="North",
		schedules=[detail],
	)
	doc.check_permission = mock.Mock()
	return doc


def test_the_task_made_from_a_schedule_row_is_dated_on_the_row(site):
	site.get_doc.return_value = schedule()
	site.db.get_value.return_value = None
	site.new_doc.return_value = Record()
	made = module.make_task_from_schedule("MAT-MSH-1", "ROW-1")
	assert (made.maintenance_schedule_detail, made.exp_start_date, made.serial_no) == (
		"ROW-1",
		date(2026, 11, 1),
		"SN-1",
	)
	assert (made.customer, made.project, made.subject) == (
		"Customer",
		"Field service",
		"Planned visit: Treadmill",
	)


def test_a_row_with_several_units_makes_a_task_with_no_unit(site):
	site.get_doc.return_value = schedule(serial_no="SN-1\nSN-2")
	site.db.get_value.return_value = None
	site.new_doc.return_value = Record()
	assert module.make_task_from_schedule("MAT-MSH-1", "ROW-1").serial_no is None


@pytest.mark.parametrize(
	("row", "open_task"),
	[("ROW-9", None), ("ROW-1", "TASK-1")],
)
def test_a_missing_row_or_one_with_an_open_task_makes_no_task(site, row, open_task):
	site.get_doc.return_value = schedule()
	site.db.get_value.return_value = open_task
	with pytest.raises(RuntimeError):
		module.make_task_from_schedule("MAT-MSH-1", row)


def test_a_row_that_is_done_makes_no_task(site):
	site.get_doc.return_value = schedule(completion_status="Fully Completed")
	with pytest.raises(RuntimeError):
		module.make_task_from_schedule("MAT-MSH-1", "ROW-1")


def test_the_claims_connections_list_its_visits_and_the_documents_that_bill_it(site):
	data = module.claim_dashboard({})
	assert data["transactions"] == [
		{"label": "Service", "items": ["Task"]},
		{"label": "Billing", "items": ["Quotation", "Sales Order", "Sales Invoice"]},
	]
	assert data["non_standard_fieldnames"] == {
		"Task": "warranty_claim",
		"Quotation": "warranty_claim",
		"Sales Order": "warranty_claim",
		"Sales Invoice": "warranty_claim",
	}


@pytest.mark.parametrize("links", [{"warranty_claim": "SER-WRN-1"}, {"maintenance_schedule_detail": "ROW-1"}])
def test_a_completed_visit_of_a_claim_or_a_row_needs_its_completion_status(site, links):
	links = {"warranty_claim": None, "maintenance_schedule_detail": None, **links}
	with pytest.raises(RuntimeError):
		module.require_completion_status(task(status="Completed", **links))
	module.require_completion_status(task(status="Completed", completion_status="Fully Completed", **links))


def test_a_completed_task_with_no_claim_or_row_needs_nothing(site):
	module.require_completion_status(task(status="Completed", warranty_claim=None))
	site.throw.assert_not_called()


def test_a_visit_of_an_issue_is_the_visit_of_its_open_claim(site):
	site.claims.open_claim_of.return_value = "SER-WRN-1"
	with mock.patch.object(module, "make_task", return_value="the visit") as make_task:
		assert module.make_task_of_issue("ISS-1") == "the visit"
	make_task.assert_called_once_with("SER-WRN-1")
	site.claims.make_warranty_claim.assert_not_called()


def test_an_issue_with_no_open_claim_opens_a_visit_that_saves_nothing_until_the_visit_is_saved(site):
	site.claims.open_claim_of.return_value = None
	unsaved = Record(
		name=None,
		new=True,
		insert=mock.Mock(),
		issue="ISS-1",
		company="Acme",
		complaint="Belt slips",
		customer="Customer",
		customer_address="Home",
		territory="North",
		serial_no="SN-1",
		item_code="TREADMILL",
	)
	site.claims.make_warranty_claim.return_value = unsaved
	site.new_doc.return_value = Record()
	made = module.make_task_of_issue("ISS-1")
	unsaved.insert.assert_not_called()
	assert (made.issue, made.warranty_claim, made.make_claim) == ("ISS-1", None, 1)
	assert (made.customer, made.serial_no, made.service_address) == ("Customer", "SN-1", "Home")


def test_saving_a_visit_of_an_issue_with_no_claim_makes_its_claim_and_links_it(site):
	site.claims.open_claim_of.return_value = None
	made = Record(name="SER-WRN-2", insert=mock.Mock())
	site.claims.make_warranty_claim.return_value = made
	visit = Record(issue="ISS-1", warranty_claim=None, make_claim=1)
	module.claim_on_insert(visit)
	site.claims.make_warranty_claim.assert_called_once_with("ISS-1")
	made.insert.assert_called_once_with()
	assert (visit.warranty_claim, visit.make_claim) == ("SER-WRN-2", 0)


def test_saving_a_visit_of_an_issue_that_got_a_claim_meanwhile_takes_that_claim(site):
	site.claims.open_claim_of.return_value = "SER-WRN-1"
	visit = Record(issue="ISS-1", warranty_claim=None, make_claim=1)
	module.claim_on_insert(visit)
	site.claims.make_warranty_claim.assert_not_called()
	assert visit.warranty_claim == "SER-WRN-1"


def test_a_task_not_marked_to_make_a_claim_makes_none(site):
	visit = Record(issue="ISS-1", warranty_claim=None, make_claim=0)
	module.claim_on_insert(visit)
	site.claims.make_warranty_claim.assert_not_called()
	assert visit.warranty_claim is None
