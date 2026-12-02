# License: MIT
"""The office's review of a contractor's finished job: Approve result, Send back and Undo approval. Each call is tried on a
Task the contractor finished (Pending Review), with the Purchase Order and the Supplier's pay type beside it."""

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import finish_rules
from hub_erp.service.contractors import review as module


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


class Missing(Exception):
	pass


def throw(message, exc=Exception):
	raise exc(message)


def waiting_task(**values):
	"""T1, which Acme Repair finished on Nov 2 after 1.5 hours on site; the office has not looked at it yet."""
	doc = mock.MagicMock(
		name="T1",
		status="Pending Review",
		contractor="Acme Repair",
		contractor_hours=1.5,
		completed_on=date(2026, 11, 2),
		review_date=date(2026, 11, 5),
		review_note=None,
		completed_by=None,
		**values,
	)
	doc.name = "T1"
	return doc


@pytest.fixture
def site():
	"""Acme Repair is paid per hour, accepted T1 and has the Purchase Order PO-1 for it. The person is mia@hub.example, who may write
	a Task. `site.billed` is whether a Purchase Invoice exists for PO-1, and `site.claim` is the Warranty Claim of T1 once the save's
	hooks have run."""
	doc = waiting_task()
	pay = {"labor_pricing": "Per hour"}
	billed = {"yes": False}

	claim = {"status": "Work In Progress"}

	def get_value(doctype, name, field):
		if doctype == "Warranty Claim":
			return claim["status"]
		assert (doctype, name, field) == ("Supplier", "Acme Repair", "labor_pricing")
		return pay["labor_pricing"]

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value: float(value or 0)),
		mock.patch.object(module, "getdate", side_effect=lambda value: value),
		mock.patch.object(module, "today", return_value=date(2026, 11, 4)),
		mock.patch.object(finish_rules, "_", side_effect=lambda text: text),
		mock.patch.object(module.purchase_order, "change_labor_hours", return_value=True) as change_hours,
		mock.patch.object(module.purchase_order, "is_billed", side_effect=lambda order: billed["yes"]),
	):
		frappe.PermissionError = Denied
		frappe.ValidationError = Invalid
		frappe.MandatoryError = Missing
		frappe.throw.side_effect = throw
		frappe.session.user = "mia@hub.example"
		frappe.get_doc.return_value = doc
		frappe.db.get_value.side_effect = get_value
		frappe.get_all.return_value = [{"purchase_order": "PO-1"}]
		yield SimpleNamespace(
			frappe=frappe, doc=doc, pay=pay, billed=billed, claim=claim, change_hours=change_hours
		)


def comment_of(doc):
	(kind, text), _kwargs = doc.add_comment.call_args
	assert kind == "Info"
	return text


# Approve result


def test_approving_corrected_hours_sets_the_order_hours_closes_the_task_and_keeps_the_finish_day(site):
	result = module.approve_result("T1", hours=2.25)

	site.change_hours.assert_called_once_with("PO-1", 2.25)
	assert (site.doc.status, site.doc.completed_by, site.doc.contractor_hours) == (
		"Completed",
		"mia@hub.example",
		2.25,
	)
	assert site.doc.completed_on == date(2026, 11, 2)
	# Only a job that waits for review has a Review Date, so a job reopened later is not taken for one (`visits.waiting`).
	assert site.doc.review_date is None
	site.doc.save.assert_called_once_with()
	assert result["status"] == "Completed"
	assert "mia@hub.example approved the result" in comment_of(site.doc)


def test_approving_with_no_correction_pays_the_hours_the_contractor_wrote(site):
	module.approve_result("T1")

	site.change_hours.assert_called_once_with("PO-1", 1.5)
	assert site.doc.contractor_hours == 1.5


def test_a_job_that_became_overdue_while_it_waited_can_still_be_approved(site):
	site.doc.status = "Overdue"

	module.approve_result("T1")

	assert site.doc.status == "Completed"


def test_approving_a_flat_pay_job_leaves_the_order_alone(site):
	site.pay["labor_pricing"] = "Flat per visit"

	module.approve_result("T1")

	site.change_hours.assert_not_called()
	assert site.doc.status == "Completed"


def test_approving_says_so_on_the_task_when_the_order_could_not_take_the_hours(site):
	site.change_hours.return_value = False

	module.approve_result("T1")

	assert site.doc.status == "Completed"
	assert "Purchase Order PO-1 was not changed" in comment_of(site.doc)


@pytest.mark.parametrize("hours", [0, 25, 1.3])
def test_hours_the_office_types_follow_the_finish_forms_rule(site, hours):
	with pytest.raises(Invalid, match="Hours on site"):
		module.approve_result("T1", hours=hours)

	site.doc.save.assert_not_called()
	site.change_hours.assert_not_called()


def test_an_hourly_job_with_no_hours_at_all_is_not_approved(site):
	site.doc.contractor_hours = None

	with pytest.raises(Invalid, match="Write the hours"):
		module.approve_result("T1")

	site.doc.save.assert_not_called()


@pytest.mark.parametrize("status", ["Working", "Completed", "Open", "Cancelled"])
def test_only_a_job_waiting_for_review_can_be_approved_or_sent_back(site, status):
	site.doc.status = status

	with pytest.raises(Invalid, match="not waiting for review"):
		module.approve_result("T1")
	with pytest.raises(Invalid, match="not waiting for review"):
		module.send_back_result("T1", "A note")

	site.doc.save.assert_not_called()


def test_an_overdue_job_with_no_review_date_is_an_ordinary_late_job_not_a_result(site):
	site.doc.status = "Overdue"
	site.doc.review_date = None

	with pytest.raises(Invalid, match="not waiting for review"):
		module.approve_result("T1")


@pytest.mark.parametrize("call", ["approve_result", "send_back_result", "undo_approval"])
def test_a_person_who_may_not_write_the_task_is_refused_before_anything_changes(site, call):
	site.doc.check_permission.side_effect = Denied
	site.doc.status = "Completed" if call == "undo_approval" else "Pending Review"

	with pytest.raises(Denied):
		getattr(module, call)("T1", *(["A note"] if call == "send_back_result" else []))

	site.doc.save.assert_not_called()
	site.change_hours.assert_not_called()


# Send back


def test_sending_back_needs_a_note(site):
	for note in (None, "", "   "):
		with pytest.raises(Missing, match="Write a note"):
			module.send_back_result("T1", note)

	site.doc.save.assert_not_called()


def test_sending_back_puts_the_job_in_working_with_the_note_and_forgets_the_finish_day_and_review_date(site):
	module.send_back_result("T1", "  The belt photo is blurry.  ")

	assert (site.doc.status, site.doc.review_note) == ("Working", "The belt photo is blurry.")
	assert (site.doc.completed_on, site.doc.review_date) == (None, None)
	site.doc.save.assert_called_once_with()
	assert "mia@hub.example sent the result back: The belt photo is blurry." in comment_of(site.doc)
	site.change_hours.assert_not_called()


# Undo approval


def approved_task(site):
	site.doc.status = "Completed"
	site.doc.completed_by = "mia@hub.example"

	def reopen():
		# The ERP clears Completed On and Completed By when a Completed Task is reopened.
		site.doc.completed_on = None
		site.doc.completed_by = None

	site.doc.save.side_effect = reopen
	site.doc.completed_on = date(2026, 11, 2)


def test_undoing_an_approval_sends_the_job_back_to_pending_review_on_the_day_it_was_finished(site):
	approved_task(site)

	module.undo_approval("T1")

	assert site.doc.status == "Pending Review"
	site.doc.db_set.assert_called_once_with(
		{"completed_on": date(2026, 11, 2), "review_date": date(2026, 11, 5)}
	)


def test_undoing_an_approval_says_so_on_the_task_when_the_claim_stays_closed_because_another_visit_closed_it(
	site,
):
	approved_task(site)
	site.doc.warranty_claim = "WC-1"
	site.claim["status"] = "Closed"

	module.undo_approval("T1")

	texts = [call.args[1] for call in site.doc.add_comment.call_args_list]
	assert "Warranty Claim WC-1 was left Closed: another visit closed it." in texts


def test_undoing_an_approval_that_reopened_the_claim_says_nothing_about_it(site):
	approved_task(site)
	site.doc.warranty_claim = "WC-1"
	site.claim["status"] = "Work In Progress"

	module.undo_approval("T1")

	texts = [call.args[1] for call in site.doc.add_comment.call_args_list]
	assert not any("left Closed" in text for text in texts)


def test_undoing_an_approval_is_refused_once_a_purchase_invoice_exists_for_the_order(site):
	approved_task(site)
	site.billed["yes"] = True

	with pytest.raises(Invalid, match="Purchase Invoice"):
		module.undo_approval("T1")

	site.doc.save.assert_not_called()


def test_only_an_approved_contractor_job_can_be_undone(site):
	for status, contractor in (("Pending Review", "Acme Repair"), ("Completed", None)):
		site.doc.status, site.doc.contractor = status, contractor
		with pytest.raises(Invalid, match="not an approved"):
			module.undo_approval("T1")

	site.doc.save.assert_not_called()


# A job that leaves review by hand


class Saved(SimpleNamespace):
	"""A Task as its `validate` hook sees it."""

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)


def test_a_waiting_job_moved_to_working_by_hand_is_not_waiting_once_erpnext_turns_it_overdue():
	doc = Saved(status="Working", contractor="Acme Repair", review_date=date(2026, 11, 5))

	module.drop_review_date(doc)
	# The ERP's daily job writes Overdue straight to the database: no hook runs.
	doc.status = "Overdue"

	assert doc.review_date is None
	assert module.visits.waiting(doc.status, doc.review_date) is False


@pytest.mark.parametrize("status", ["Pending Review", "Overdue"])
def test_a_result_that_waits_for_review_keeps_its_review_date(status):
	doc = Saved(status=status, contractor="Acme Repair", review_date=date(2026, 11, 5))

	module.drop_review_date(doc)

	assert module.visits.waiting(doc.status, doc.review_date) is True


def test_a_task_with_no_contractor_keeps_erpnexts_own_review_date():
	doc = Saved(status="Working", contractor=None, review_date=date(2026, 11, 5))

	module.drop_review_date(doc)

	assert doc.review_date == date(2026, 11, 5)
