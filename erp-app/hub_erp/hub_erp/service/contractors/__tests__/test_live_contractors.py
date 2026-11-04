# License: MIT
"""Checks of the contractors on a real ERPNext site: the fields and the starting setup, the ranked list of the Contractor
Explorer, and Book visit.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with Frappe mocked). On a
bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.contractors.__tests__.test_live_contractors

Everything the tests make is rolled back at the end.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests import IntegrationTestCase

from hub_erp.service.apply import apply_service_fields, seed_service
from hub_erp.service.contractors import api, offers, settings

PRICE_LIST = "CT Contractor Prices"
STATE = "CT State"
CITY = "CT City"
MODEL = "CT-MODEL"
VARIANT = "CT-MODEL-BLK"
OTHER_MODEL = "CT-OTHER"
MODEL_SKILL = "CT Model certified"
CERTIFIED = "CT Certified Repair"
NEARBY = "CT Nearby Techs"
FARAWAY = "CT Faraway Service"
NOT_A_CONTRACTOR = "CT Parts Supplier"
REP = "ct-rep@example.com"
OUTSIDER = "ct-outsider@example.com"
TEMPLATE = "CT Contractor Job"


@contextmanager
def as_user(email):
	frappe.set_user(email)
	try:
		yield
	finally:
		frappe.set_user("Administrator")


def ensure(doctype, name, values):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	return name


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}
		)
		for role in roles:
			user.append("roles", {"role": role})
		user.insert(ignore_permissions=True)


def make_contractor(name, group, prefixes="", territories=(), skills=(), pricing="", fee=None, rate=None):
	ensure(
		"Supplier",
		name,
		{
			"supplier_name": name,
			"supplier_group": group,
			"postal_code_prefixes": prefixes,
			"contractor_territories": [{"territory": territory} for territory in territories],
			"contractor_skills": [{"skill": skill} for skill in skills],
			"labor_pricing": pricing,
			"email_id": f"jobs@{name.lower().replace(' ', '-')}.example.com",
			"default_price_list": PRICE_LIST,
		},
	)
	for item, amount in ((settings.visit_fee_item(), fee), (settings.labor_hour_item(), rate)):
		if amount is not None:
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"price_list": PRICE_LIST,
					"item_code": item,
					"price_list_rate": amount,
					"supplier": name,
				}
			).insert(ignore_permissions=True)


def names(page):
	return [row["supplier"] for row in page["rows"]]


def ours(page):
	"""The test's own contractors in the list, in its order: the site may have others."""
	return [name for name in names(page) if name in (CERTIFIED, NEARBY, FARAWAY)]


class TestContractorsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		apply_service_fields()
		seed_service()
		group = settings.contractor_group()
		ensure("Price List", PRICE_LIST, {"price_list_name": PRICE_LIST, "buying": 1, "currency": "USD"})
		ensure(
			"Territory",
			STATE,
			{"territory_name": STATE, "parent_territory": "All Territories", "is_group": 1},
		)
		ensure("Territory", CITY, {"territory_name": CITY, "parent_territory": STATE})
		item_group = frappe.db.get_value("Item Group", {"is_group": 0})
		for code, variant_of in ((MODEL, None), (OTHER_MODEL, None)):
			ensure("Item", code, {"item_code": code, "item_group": item_group, "stock_uom": "Nos"})
		ensure(
			"Item",
			VARIANT,
			{"item_code": VARIANT, "item_group": item_group, "stock_uom": "Nos", "description": VARIANT},
		)
		frappe.db.set_value("Item", VARIANT, "variant_of", MODEL)
		ensure("Service Skill", MODEL_SKILL, {"skill_name": MODEL_SKILL, "item_code": MODEL})
		# The design's example: the certified contractor charges a visit fee and hours, the nearby one a flat fee, the
		# faraway one only hours, and is cheaper for a short visit.
		make_contractor(CERTIFIED, group, "787", (), (MODEL_SKILL,), "Visit fee + per hour", 49, 95)
		make_contractor(NEARBY, group, "", (STATE,), (), "Flat per visit", 150)
		make_contractor(FARAWAY, group, "786", (), (MODEL_SKILL,), "Per hour", None, 20)
		ensure(
			"Supplier",
			NOT_A_CONTRACTOR,
			{
				"supplier_name": NOT_A_CONTRACTOR,
				"supplier_group": frappe.db.get_value(
					"Supplier Group", {"is_group": 0, "name": ["!=", group]}
				),
			},
		)
		make_user(REP, ("Projects User",))
		make_user(OUTSIDER, ())
		ensure(
			"Email Template",
			TEMPLATE,
			{"name": TEMPLATE, "subject": "Visit {{ name }}", "response": "Please take visit {{ name }}."},
		)

	def visit(self, **values):
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": "CT Visit",
				"address_line1": "1 Main St",
				"city": "Austin",
				"pincode": "78704",
				"country": "United States",
			}
		).insert(ignore_permissions=True)
		return frappe.get_doc(
			{
				"doctype": "Task",
				"subject": "CT visit",
				"service_address": address.name,
				"territory": CITY,
				"item_code": VARIANT,
				**values,
			}
		).insert(ignore_permissions=True)

	def test_the_fields_and_the_starting_setup_are_made_and_a_second_run_changes_nothing(self):
		for doctype, fieldname in (
			("Supplier", "postal_code_prefixes"),
			("Supplier", "contractor_territories"),
			("Supplier", "contractor_skills"),
			("Supplier", "labor_pricing"),
			("Task", "contractor"),
			("Task", "no_contractor_reason"),
			("Task", "required_skills"),
			("Task", "dealer"),
			("Task", "assignment_status"),
			("Customer", "preferred_contractors"),
			("Support Settings", settings.GROUP),
		):
			self.assertTrue(frappe.get_meta(doctype).has_field(fieldname), f"{doctype}.{fieldname}")
		self.assertEqual(settings.contractor_group(), "Contractors")
		self.assertEqual(settings.visit_fee_item(), "Visit fee")
		self.assertEqual(settings.labor_hour_item(), "Labor hour")
		self.assertEqual(frappe.db.get_value("Item", "Labor hour", "is_stock_item"), 0)
		apply_service_fields()
		self.assertEqual(seed_service(), [])

	def test_the_list_is_ranked_by_area_then_skills_then_estimate(self):
		page = api.find_contractors(
			{"postal_code": "78704", "territory": CITY, "item_code": VARIANT, "hours": 1.5}
		)
		self.assertEqual(ours(page), [CERTIFIED, NEARBY, FARAWAY])
		rows = {row["supplier"]: row for row in page["rows"]}
		self.assertEqual(rows[CERTIFIED]["serves_area"], "787")
		self.assertEqual(rows[NEARBY]["serves_area"], STATE)
		self.assertEqual(rows[FARAWAY]["serves_area"], "")
		self.assertEqual([rows[name]["has_skills"] for name in (CERTIFIED, NEARBY, FARAWAY)], [0, 0, 0])
		self.assertEqual(
			[rows[name]["nice_count"] for name in (CERTIFIED, NEARBY, FARAWAY)],
			[1, 0, 1],
			"a model skill is a nice-to-have until Support Settings says otherwise",
		)
		self.assertEqual(rows[CERTIFIED]["estimate"], 191.5)
		self.assertEqual(rows[NEARBY]["estimate"], 150)
		self.assertEqual(rows[FARAWAY]["estimate"], 30)
		self.assertNotIn(NOT_A_CONTRACTOR, names(page))

	def test_a_visit_of_a_variant_needs_its_templates_skill(self):
		visit = self.visit()
		self.assertEqual(
			[(row.skill, row.importance) for row in visit.required_skills], [(MODEL_SKILL, "Nice to have")]
		)

	def test_a_must_have_skill_ranks_those_who_have_it_first(self):
		page = api.find_contractors({"postal_code": "78704", "territory": CITY, "skill": MODEL_SKILL})
		self.assertEqual(ours(page), [CERTIFIED, NEARBY, FARAWAY])
		rows = {row["supplier"]: row for row in page["rows"]}
		self.assertEqual(rows[NEARBY]["missing_skills"], MODEL_SKILL)
		skilled = api.find_contractors({"skill": MODEL_SKILL, "skilled_only": 1})
		self.assertEqual(sorted(ours(skilled)), sorted([CERTIFIED, FARAWAY]))

	def test_the_filters_narrow_the_list(self):
		area = api.find_contractors({"postal_code": "78704", "territory": CITY, "area_only": 1})
		self.assertEqual(ours(area), [CERTIFIED, NEARBY])
		flat = api.find_contractors({"labor_pricing": "Flat per visit"})
		self.assertIn(NEARBY, names(flat))
		self.assertNotIn(CERTIFIED, names(flat))
		typed = api.find_contractors({"columns": {"supplier_name": "faraway"}})
		self.assertEqual(ours(typed), [FARAWAY])
		paged = api.find_contractors({}, start=0, page_length=1)
		self.assertEqual((len(paged["rows"]), paged["next_start"]), (1, 1))
		with self.assertRaises(frappe.ValidationError):
			api.find_contractors({}, sort_by="email_id")

	def test_book_visit_opens_with_the_visits_postal_code_territory_and_model(self):
		task = self.visit()
		self.assertEqual(
			api.picker_filters(task.name),
			{
				"postal_code": "78704",
				"territory": CITY,
				"item_code": VARIANT,
				"dealer": "",
				"task": task.name,
				"hours": settings.estimate_hours(),
			},
		)

	def test_a_pick_offers_the_visit_and_an_accept_gives_it_to_the_contractor(self):
		task = self.visit()
		booked = api.book_visit(task.name, contractor=CERTIFIED)
		self.assertEqual((booked["task"], booked["contractor"]), (task.name, CERTIFIED))
		self.assertEqual(
			frappe.db.get_value("Task", task.name, ["contractor", "assignment_status"]), (None, "Offered")
		)
		offer = frappe.get_all(
			"Contractor Offer", filters={"reference_name": task.name}, fields=["name", "status", "reply_by"]
		)[0]
		self.assertEqual(offer.status, "Offered")
		self.assertGreater(offer.reply_by, frappe.utils.now_datetime())
		self.assertTrue(offers.answer(offer.name, True))
		self.assertEqual(
			frappe.db.get_value("Task", task.name, ["contractor", "assignment_status"]),
			(CERTIFIED, "Accepted"),
		)

	def test_an_accept_sends_the_job_by_the_notification_and_a_site_with_no_template_sends_none(self):
		frappe.db.set_single_value("Support Settings", settings.JOB_EMAIL_TEMPLATE, TEMPLATE)
		task = self.visit()
		api.book_visit(task.name, contractor=CERTIFIED)
		offer = frappe.db.get_value("Contractor Offer", {"reference_name": task.name}, "name")
		with mock.patch.object(frappe, "sendmail") as sendmail:
			offers.answer(offer, True)
		sent = sendmail.call_args.kwargs
		self.assertEqual(sent["recipients"], ["jobs@ct-certified-repair.example.com"])
		self.assertEqual(sent["subject"], f"Visit {task.name}")

		frappe.db.set_single_value("Support Settings", settings.JOB_EMAIL_TEMPLATE, None)
		other = self.visit()
		api.book_visit(other.name, contractor=CERTIFIED)
		with mock.patch.object(frappe, "sendmail") as sendmail:
			offers.answer(
				frappe.db.get_value("Contractor Offer", {"reference_name": other.name}, "name"), True
			)
		sendmail.assert_not_called()

	def test_a_visit_with_a_contractor_is_refused_a_new_offer(self):
		task = self.visit(contractor=CERTIFIED)
		with self.assertRaises(frappe.ValidationError):
			api.book_visit(task.name, contractor=NEARBY)

	def test_no_contractor_writes_the_reason_and_clears_the_contractor(self):
		task = self.visit(contractor=CERTIFIED)
		api.book_visit(task.name, no_contractor_reason="Nobody serves the area this week")
		self.assertEqual(
			frappe.db.get_value("Task", task.name, ["contractor", "no_contractor_reason"]),
			(None, "Nobody serves the area this week"),
		)

	def test_booking_another_contractor_withdraws_the_open_offer(self):
		task = self.visit()
		for contractor in (CERTIFIED, NEARBY, CERTIFIED):
			api.book_visit(task.name, contractor=contractor)
		rows = frappe.get_all(
			"Contractor Offer",
			filters={"reference_doctype": "Task", "reference_name": task.name},
			fields=["contractor", "status"],
			order_by="creation asc",
		)
		self.assertEqual(
			[(row.contractor, row.status) for row in rows],
			[(CERTIFIED, "Withdrawn"), (NEARBY, "Withdrawn"), (CERTIFIED, "Offered")],
		)

	def test_book_visit_refuses_a_supplier_that_is_not_a_contractor_and_an_empty_answer(self):
		task = self.visit()
		with self.assertRaises(frappe.ValidationError):
			api.book_visit(task.name, contractor=NOT_A_CONTRACTOR)
		with self.assertRaises(frappe.ValidationError):
			api.book_visit(task.name)

	def test_the_person_who_books_visits_may_list_contractors_and_a_stranger_may_not(self):
		with as_user(REP):
			self.assertIn(CERTIFIED, names(api.find_contractors({})))
		with as_user(OUTSIDER), self.assertRaises(frappe.PermissionError):
			api.find_contractors({})
