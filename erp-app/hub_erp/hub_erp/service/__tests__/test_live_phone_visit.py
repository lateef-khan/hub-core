# License: MIT
"""Checks of Field Service on a real ERPNext site: the calls behind the website page `/field-service`, with the rights of
a person who has only the roles of the Role Profile "Technician".

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_phone_visit

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.desk.form.assign_to import add as assign
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from hub_erp.service import claims, field_service, phone_visit
from hub_erp.service.__tests__.test_live_claims import (
	CUSTOMER,
	OTHER_UNIT,
	OUTSIDER,
	PARTS_COMPONENT,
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
from hub_erp.service.desk.role_profile import TECHNICIAN_PROFILE, TECHNICIAN_ROLES, make_technician_profile

TECHNICIAN = "sc-technician@example.com"
COLLEAGUE = "sc-colleague@example.com"
PROJECT_NAME = "SC Phone Visits"
LABOR = "SC-PHONE-LABOR"  # the service Item of the visit time
PHONE = "+1 512 555 0142"
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAHnOcpgAAAABJRU5ErkJggg=="


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()


def make_visit(claim=None, assigned_to=TECHNICIAN, days=0, subject="Visit", **values):
	"""A visit Task of the claim, planned `days` from today (none when `days` is None), assigned to a person."""
	task = frappe.get_doc(
		{"doctype": "Task", "subject": subject, "warranty_claim": claim.name if claim else None, **values}
	)
	if days is not None:
		day = add_days(nowdate(), days)
		task.exp_start_date, task.exp_end_date = f"{day} 09:00:00", f"{day} 11:00:00"
	task.insert()
	if assigned_to:
		assign({"doctype": "Task", "name": task.name, "assign_to": [assigned_to], "description": "visit"})
	return task


class TestPhoneVisitLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()
		cover(UNIT, parts_days=365, labor_days=-1)
		cover(OTHER_UNIT, parts_days=365, labor_days=365)
		make_item(LABOR)
		list_item(WORK_COMPONENT, LABOR)
		frappe.db.set_single_value("Support Settings", "labor_item", LABOR)
		make_technician_profile()
		make_user(TECHNICIAN, TECHNICIAN_ROLES)
		make_user(COLLEAGUE, TECHNICIAN_ROLES)
		frappe.db.set_value("Customer", CUSTOMER, "mobile_no", PHONE)

	def make_claim_and_address(self, serial_no=UNIT, **values):
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "SC Site",
				"address_type": "Shipping",
				"address_line1": "418 Barton Springs Rd",
				"city": "Austin",
				"state": "TX",
				"pincode": "78704",
				"country": "United States",
				"links": [{"link_doctype": "Customer", "link_name": CUSTOMER}],
			}
		).insert()
		claim = make_claim(serial_no=serial_no, customer_address=address.name, **values).insert()
		return claim, address

	def test_the_technician_profile_is_the_roles_the_page_needs_and_the_page_opens_for_them_only(self):
		roles = frappe.get_all("Has Role", filters={"parent": TECHNICIAN_PROFILE}, pluck="role")
		assert sorted(roles) == sorted(TECHNICIAN_ROLES)
		with as_user(TECHNICIAN):
			assert field_service.may_open()
		with as_user(OUTSIDER):
			assert not field_service.may_open()

	def test_my_visits_has_the_callers_open_visits_in_groups_with_today_first(self):
		claim, _address = self.make_claim_and_address()
		earlier = make_visit(claim, days=-1, subject="Earlier")
		today = make_visit(claim, days=0, subject="Today")
		later = make_visit(claim, days=3, subject="Later")
		undated = make_visit(claim, days=None, subject="No day")
		colleagues = make_visit(claim, assigned_to=COLLEAGUE, subject="A colleague's")
		done = make_visit(claim, subject="Done")
		done.status, done.completion_status = "Completed", "Partially Completed"
		done.save()
		not_a_visit = make_visit(None, subject="Not a visit")

		with as_user(TECHNICIAN):
			groups = phone_visit.my_visits()["groups"]

		mine = {earlier.name, today.name, later.name, undated.name}
		shown = [
			(group["key"], [v["name"] for v in group["visits"] if v["name"] in mine]) for group in groups
		]
		assert [row for row in shown if row[1]] == [
			("today", [today.name]),
			("earlier", [earlier.name]),
			("later", [later.name]),
			("unscheduled", [undated.name]),
		]
		listed = {v["name"] for group in groups for v in group["visits"]}
		assert not listed & {colleagues.name, done.name, not_a_visit.name}

	def test_a_listed_visit_names_the_customer_the_address_the_unit_and_the_claims_coverage(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			visits = [v for group in phone_visit.my_visits()["groups"] for v in group["visits"]]
		visit = next(v for v in visits if v["name"] == task.name)

		assert visit["customer_name"] == CUSTOMER
		assert visit["address"] == "418 Barton Springs Rd, Austin, TX 78704"
		assert visit["serial_no"] == UNIT
		assert [(row["component"], row["covered"]) for row in visit["components"]] == [
			(PARTS_COMPONENT, 1),
			(WORK_COMPONENT, 0),
		]

	def test_a_visit_has_what_the_technician_needs_on_site(self):
		claim, address = self.make_claim_and_address(complaint="<p>Belt slips.</p>")
		claim.append("parts", {"action": "Add", "item_code": "SC-BELT", "qty": 1, "covered": 1})
		claim.save()
		task = make_visit(claim, service_address=address.name)

		with as_user(TECHNICIAN):
			visit = phone_visit.get_visit(task.name)

		assert (visit["customer_name"], visit["phone"], visit["tel"]) == (CUSTOMER, PHONE, "+15125550142")
		assert visit["address"] == "418 Barton Springs Rd, Austin, TX 78704"
		assert visit["maps_url"] == (
			"https://www.google.com/maps/dir/?api=1&destination=418%20Barton%20Springs%20Rd%2C%20Austin%2C%20TX%2078704"
		)
		assert visit["serial_no"] == UNIT
		assert [(row["component"], row["covered"]) for row in visit["components"]] == [
			(PARTS_COMPONENT, 1),
			(WORK_COMPONENT, 0),
		]
		assert visit["problem"] == "Belt slips."
		assert [(row["action"], row["item_code"], row["covered"]) for row in visit["parts"]] == [
			("Add", "SC-BELT", 1)
		]
		assert (visit["is_done"], visit["can_write"], visit["hours_logged"]) == (False, True, 0)

	def test_a_task_that_is_not_a_visit_is_refused(self):
		plain = make_visit(None)

		with as_user(TECHNICIAN), self.assertRaises(frappe.ValidationError):
			phone_visit.get_visit(plain.name)

	def test_a_person_who_may_not_read_tasks_is_refused(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)

		with as_user(OUTSIDER):
			with self.assertRaises(frappe.PermissionError):
				phone_visit.get_visit(task.name)
			with self.assertRaises(frappe.PermissionError):
				phone_visit.my_visits()
			with self.assertRaises(frappe.PermissionError):
				phone_visit.complete_visit(task.name, "Fully Completed")
		assert frappe.db.get_value("Task", task.name, "status") == "Open"

	def test_starting_the_timer_makes_the_visit_working_and_its_claim_work_in_progress(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			started = phone_visit.start_visit(task.name)

		assert started["status"] == "Working" and started["started_at"]
		assert frappe.db.get_value("Task", task.name, "status") == "Working"
		assert frappe.db.get_value("Warranty Claim", claim.name, "status") == "Work In Progress"

	def test_stopping_the_timer_writes_one_row_of_a_timesheet_on_the_visit(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim, project=frappe.db.get_value("Project", {}, "name"))
		start = now_datetime()

		with as_user(TECHNICIAN):
			logged = phone_visit.log_time(
				task.name, start.isoformat(), add_to_date(start, minutes=90).isoformat(), "belt"
			)

		rows = frappe.get_all(
			"Timesheet Detail",
			filters={"task": task.name},
			fields=["parent", "hours", "from_time", "is_billable", "description", "owner"],
		)
		assert len(rows) == 1
		assert (rows[0].hours, rows[0].description, rows[0].owner) == (1.5, "belt", TECHNICIAN)
		assert rows[0].parent == logged["timesheet"]
		assert logged["hours_logged"] == 1.5

	def test_a_row_is_billable_when_the_claims_labor_is_not_covered_and_free_when_it_is(self):
		billed, _address = self.make_claim_and_address(serial_no=UNIT)
		free, _address = self.make_claim_and_address(serial_no=OTHER_UNIT)
		start = now_datetime()
		hours = {}

		with as_user(TECHNICIAN):
			for claim in (billed, free):
				task = make_visit(claim)
				phone_visit.log_time(task.name, start.isoformat(), add_to_date(start, hours=1).isoformat())
				hours[claim.name] = frappe.db.get_value(
					"Timesheet Detail", {"task": task.name}, "is_billable"
				)

		assert hours == {billed.name: 1, free.name: 0}

	def test_later_stops_of_the_same_visit_add_rows_to_the_same_draft_timesheet(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)
		start = now_datetime()

		with as_user(TECHNICIAN):
			first = phone_visit.log_time(
				task.name, start.isoformat(), add_to_date(start, hours=1).isoformat()
			)
			second = phone_visit.log_time(
				task.name, add_to_date(start, hours=2).isoformat(), add_to_date(start, hours=2.5).isoformat()
			)

		assert first["timesheet"] == second["timesheet"]
		assert second["hours_logged"] == 1.5
		assert frappe.db.count("Timesheet Detail", {"task": task.name}) == 2

	def test_a_timer_that_ends_before_it_starts_or_runs_over_a_day_is_refused_and_writes_nothing(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)
		start = now_datetime()

		with as_user(TECHNICIAN):
			with self.assertRaises(frappe.ValidationError):
				phone_visit.log_time(task.name, start.isoformat(), add_to_date(start, minutes=-5).isoformat())
			with self.assertRaises(frappe.ValidationError):
				phone_visit.log_time(task.name, start.isoformat(), add_to_date(start, hours=25).isoformat())

		assert frappe.db.count("Timesheet Detail", {"task": task.name}) == 0

	def test_a_fully_completed_visit_writes_the_task_fields_closes_the_claim_and_resolves_the_issue(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			done = phone_visit.complete_visit(
				task.name, "Fully Completed", " Belt replaced ", "Jane Alvarez", PNG
			)

		saved = frappe.db.get_value(
			"Task",
			task.name,
			["status", "completion_status", "work_done", "signed_by", "customer_signature", "completed_on"],
			as_dict=True,
		)
		assert (saved.status, saved.completion_status, saved.work_done, saved.signed_by) == (
			"Completed",
			"Fully Completed",
			"Belt replaced",
			"Jane Alvarez",
		)
		assert saved.customer_signature == PNG and str(saved.completed_on) == nowdate()
		closed = frappe.db.get_value(
			"Warranty Claim", claim.name, ["status", "resolution_details"], as_dict=True
		)
		assert (closed.status, closed.resolution_details) == ("Closed", "Belt replaced")
		assert frappe.db.get_value("Issue", issue.name, "status") == "Resolved"
		assert (done["is_done"], done["signed"], done["completion_status"]) == (True, True, "Fully Completed")

	def test_a_partly_completed_visit_leaves_the_claim_and_the_issue_open(self):
		issue = make_issue(serial_no=UNIT).insert()
		claim = claims.make_warranty_claim(issue.name).insert()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			phone_visit.complete_visit(task.name, "Partially Completed", "Part ordered")

		assert frappe.db.get_value("Task", task.name, "status") == "Completed"
		assert frappe.db.get_value("Warranty Claim", claim.name, "status") == "Work In Progress"
		assert frappe.db.get_value("Issue", issue.name, "status") == "Open"

	def test_a_visit_is_not_completed_without_how_it_ended_or_with_a_signature_the_pad_did_not_make(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			with self.assertRaises(frappe.MandatoryError):
				phone_visit.complete_visit(task.name, "", "Work")
			with self.assertRaises(frappe.ValidationError):
				phone_visit.complete_visit(
					task.name, "Fully Completed", "Work", "Jane", "javascript:alert(1)"
				)

		assert frappe.db.get_value("Task", task.name, ["status", "customer_signature"]) == ("Open", None)

	def test_a_completed_visit_cannot_be_completed_again(self):
		claim, _address = self.make_claim_and_address()
		task = make_visit(claim)

		with as_user(TECHNICIAN):
			phone_visit.complete_visit(task.name, "Fully Completed", "First")
			with self.assertRaises(frappe.ValidationError):
				phone_visit.complete_visit(task.name, "Fully Completed", "Second")

		assert frappe.db.get_value("Task", task.name, "work_done") == "First"
