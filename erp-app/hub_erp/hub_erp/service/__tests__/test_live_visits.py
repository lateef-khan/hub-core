# License: MIT
"""Checks of the visit on a real ERP site: the Task made from a Warranty Claim or a Maintenance Schedule row, what
a saved Task does to what it serves, the cancel guard, and the billable default of a Timesheet row.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_visits

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from hub_erp.ai_agents.__tests__.live_agent import DRAFT, READ, make_agent
from hub_erp.service import claims, visits
from hub_erp.service.__tests__.test_live_claims import (
	COMPANY,
	CUSTOMER,
	ITEM,
	OTHER_UNIT,
	PART,
	SERVICE_AGENT_READS,
	UNIT,
	WORK_COMPONENT,
	as_user,
	cover,
	list_item,
	make_claim,
	make_issue,
	make_item,
	make_masters,
)
from hub_erp.service.apply import apply_service_fields, seed_service

LABOR = "SC-VISIT-LABOR"  # the service Item of the visit time
PLANNER = "SC Planner"
PROJECT_NAME = "SC Field Service"
PROJECT = None  # the Project's name, set with the masters


def make_task(**values):
	return frappe.get_doc({"doctype": "Task", "subject": "Visit", **values})


def complete(task, completion_status="Fully Completed", work_done="Belt replaced"):
	task.status = "Completed"
	task.completion_status = completion_status
	task.work_done = work_done
	task.save()
	return task


def claim_row(name, *fields):
	return frappe.db.get_value("Warranty Claim", name, list(fields), as_dict=True)


def make_timesheet(task):
	start = now_datetime()
	return frappe.get_doc(
		{
			"doctype": "Timesheet",
			"company": COMPANY,
			"time_logs": [
				{
					"activity_type": frappe.db.get_value("Activity Type", {}, "name"),
					"from_time": start,
					"to_time": add_to_date(start, hours=2),
					"hours": 2,
					"task": task,
				}
			],
		}
	)


class TestVisitsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)
		make_item(LABOR)
		list_item(WORK_COMPONENT, LABOR)
		frappe.db.set_single_value("Support Settings", "labor_item", LABOR)
		global PROJECT
		PROJECT = frappe.db.get_value("Project", {"project_name": PROJECT_NAME})
		if not PROJECT:
			PROJECT = frappe.get_doc({"doctype": "Project", "project_name": PROJECT_NAME}).insert().name
		if not frappe.db.exists("Sales Person", PLANNER):
			frappe.get_doc(
				{"doctype": "Sales Person", "sales_person_name": PLANNER, "parent_sales_person": "Sales Team"}
			).insert()

	def test_the_task_fields_and_the_setting_are_made_and_a_second_run_changes_nothing(self):
		for fieldname in (
			"warranty_claim",
			"maintenance_schedule_detail",
			"customer",
			"service_address",
			"serial_no",
			"item_code",
			"territory",
			"completion_status",
			"work_done",
			"signed_by",
			"customer_signature",
		):
			assert frappe.get_meta("Task").has_field(fieldname), fieldname
		assert frappe.get_meta("Support Settings").has_field("field_service_project")
		apply_service_fields()
		assert seed_service() == []

	def test_the_task_made_from_a_claim_takes_its_customer_unit_and_the_service_project(self):
		frappe.db.set_single_value("Support Settings", "field_service_project", PROJECT)
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		made = visits.make_task(claim.name)
		assert (made.warranty_claim, made.project, made.customer, made.serial_no, made.item_code) == (
			claim.name,
			PROJECT,
			CUSTOMER,
			UNIT,
			ITEM,
		)
		assert made.issue == issue.name and "Belt slips" in made.description
		saved = made.insert()
		assert frappe.db.get_value("Task", saved.name, "warranty_claim") == claim.name
		connections = frappe.get_meta("Warranty Claim").get_dashboard_data()
		assert "Task" in [item for group in connections.transactions for item in group["items"]]

	def test_a_task_typed_by_hand_with_a_claim_takes_the_claims_customer_unit_and_territory(self):
		claim = make_claim(serial_no=UNIT).insert()
		saved = make_task(warranty_claim=claim.name).insert()
		assert (saved.customer, saved.serial_no, saved.item_code) == (CUSTOMER, UNIT, ITEM)

	def test_the_claim_follows_the_visit_from_working_to_closed(self):
		claim = make_claim(serial_no=UNIT).insert()
		task = make_task(warranty_claim=claim.name).insert()
		assert claim_row(claim.name, "status").status == "Open"
		task.status = "Working"
		task.save()
		assert claim_row(claim.name, "status").status == "Work In Progress"
		complete(task, "Partially Completed")
		assert claim_row(claim.name, "status").status == "Work In Progress"
		complete(task, "Fully Completed", "Belt replaced")
		closed = claim_row(claim.name, "status", "resolution_date", "resolved_by", "resolution_details")
		assert (closed.status, closed.resolved_by, closed.resolution_details) == (
			"Closed",
			"Administrator",
			"Belt replaced",
		)
		assert closed.resolution_date

	def test_a_visit_that_goes_back_to_working_reopens_the_claim_and_clears_the_resolution(self):
		claim = make_claim(serial_no=UNIT).insert()
		task = complete(make_task(warranty_claim=claim.name).insert())
		task.status = "Working"
		task.save()
		reopened = claim_row(claim.name, "status", "resolution_date", "resolved_by", "resolution_details")
		assert (
			reopened.status,
			reopened.resolution_date,
			reopened.resolved_by,
			reopened.resolution_details,
		) == (
			"Work In Progress",
			None,
			None,
			None,
		)

	def test_a_cancelled_visit_changes_nothing_on_the_claim(self):
		claim = make_claim(serial_no=UNIT).insert()
		task = make_task(warranty_claim=claim.name).insert()
		task.status = "Cancelled"
		task.save()
		assert claim_row(claim.name, "status").status == "Open"

	def test_a_completed_visit_of_a_claim_needs_its_completion_status(self):
		claim = make_claim(serial_no=UNIT).insert()
		task = make_task(warranty_claim=claim.name).insert()
		task.status = "Completed"
		with self.assertRaises(frappe.MandatoryError):
			task.save()
		plain = make_task().insert()
		plain.status = "Completed"
		plain.save()

	def test_a_claim_cannot_be_cancelled_while_a_visit_is_open(self):
		claim = make_claim(serial_no=UNIT).insert()
		task = make_task(warranty_claim=claim.name).insert()
		claim.status = "Cancelled"
		with self.assertRaises(frappe.ValidationError):
			claim.save()
		task.status = "Cancelled"
		task.save()
		claim.reload()
		claim.status = "Cancelled"
		claim.save()
		assert claim_row(claim.name, "status").status == "Cancelled"

	def test_a_part_row_names_a_visit_of_its_own_claim_only(self):
		claim = make_claim(serial_no=UNIT).insert()
		other = make_claim(serial_no=UNIT).insert()
		mine = make_task(warranty_claim=claim.name).insert()
		theirs = make_task(warranty_claim=other.name).insert()
		claim.append("parts", {"action": "Add", "item_code": PART, "qty": 1, "task": mine.name})
		claim.save()
		claim.parts[0].task = theirs.name
		with self.assertRaises(frappe.ValidationError):
			claim.save()

	def test_a_new_time_row_is_billable_unless_the_claims_visit_time_is_covered(self):
		covered = make_claim(serial_no=OTHER_UNIT).insert()
		bare = make_claim(serial_no=UNIT).insert()
		covered_task = make_task(warranty_claim=covered.name).insert()
		bare_task = make_task(warranty_claim=bare.name).insert()
		assert make_timesheet(covered_task.name).insert().time_logs[0].is_billable == 0
		sheet = make_timesheet(bare_task.name).insert()
		assert sheet.time_logs[0].is_billable == 1
		sheet.time_logs[0].is_billable = 0
		sheet.save()
		assert sheet.reload().time_logs[0].is_billable == 0

	def test_the_approvers_override_does_not_make_the_visit_time_free(self):
		claim = make_claim(
			serial_no=UNIT, coverage_override=1, override_reason="Goodwill after the second visit"
		).insert()
		task = make_task(warranty_claim=claim.name).insert()
		assert make_timesheet(task.name).insert().time_logs[0].is_billable == 1

	def test_a_time_row_on_a_task_with_no_claim_keeps_erpnexts_default(self):
		plain = make_task().insert()
		assert make_timesheet(plain.name).insert().time_logs[0].is_billable == 0

	def make_schedule(self):
		schedule = frappe.get_doc(
			{
				"doctype": "Maintenance Schedule",
				"customer": CUSTOMER,
				"company": COMPANY,
				"transaction_date": nowdate(),
				"items": [
					{
						"item_code": PART,
						"start_date": nowdate(),
						"end_date": add_days(nowdate(), 120),
						"periodicity": "Monthly",
						"no_of_visits": 2,
						"sales_person": PLANNER,
					}
				],
			}
		)
		schedule.insert()
		schedule.generate_schedule()
		schedule.save()
		schedule.submit()
		return schedule

	def test_a_planned_visit_is_a_task_that_marks_its_schedule_row_when_it_completes(self):
		schedule = self.make_schedule()
		row = schedule.schedules[0]
		made = visits.make_task_from_schedule(schedule.name, row.name)
		assert (made.maintenance_schedule_detail, made.customer, made.item_code) == (row.name, CUSTOMER, PART)
		assert str(made.exp_start_date)[:10] == str(row.scheduled_date)
		task = made.insert()
		with self.assertRaises(frappe.ValidationError):
			visits.make_task_from_schedule(schedule.name, row.name)
		complete(task, "Fully Completed")
		done = frappe.db.get_value(
			"Maintenance Schedule Detail", row.name, ["completion_status", "actual_date"], as_dict=True
		)
		assert (done.completion_status, str(done.actual_date)) == ("Fully Completed", nowdate())
		task.status = "Cancelled"
		task.save()
		back = frappe.db.get_value(
			"Maintenance Schedule Detail", row.name, ["completion_status", "actual_date"], as_dict=True
		)
		assert (back.completion_status, back.actual_date) == ("Pending", None)

	def test_a_row_that_is_done_makes_no_task(self):
		schedule = self.make_schedule()
		row = schedule.schedules[0]
		complete(visits.make_task_from_schedule(schedule.name, row.name).insert(), "Partially Completed")
		with self.assertRaises(frappe.ValidationError):
			visits.make_task_from_schedule(schedule.name, row.name)

	def test_a_user_who_cannot_read_the_claim_gets_no_task_from_it(self):
		claim = make_claim(serial_no=UNIT).insert()
		with as_user("sc-outsider@example.com"), self.assertRaises(frappe.PermissionError):
			visits.make_task(claim.name)

	def test_the_agent_opens_a_visit_from_a_claim_as_a_draft_a_person_reviews(self):
		claim = make_claim(serial_no=UNIT).insert()
		agent = make_agent("visits-test", {"Task": DRAFT, "Warranty Claim": READ, **SERVICE_AGENT_READS})
		with as_user(agent):
			saved = visits.make_task(claim.name).insert()
		assert (saved.owner, saved.docstatus) == ("hub-ai-visits-test@erp.invalid", 0)
		assert frappe.db.get_value("Task", saved.name, "workflow_state") == "Proposed"
