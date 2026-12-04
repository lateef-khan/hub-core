# License: MIT
"""Checks of the installed base on a real ERP site: an Installation Note fills the Serial No, a return or a
cancel clears it, and the Installed Base and Service History reports list a customer's units and one unit's events.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.service.__tests__.test_live_installed_base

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

from erpnext.stock.doctype.delivery_note.delivery_note import make_installation_note, make_sales_return
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, nowdate

from hub_erp.hub_erp.report.installed_base import installed_base
from hub_erp.hub_erp.report.service_history import service_history
from hub_erp.service import coverage, history

COMPANY = "Test Company"
SHELF = "Stores - TC"
ITEM = "IB-TREADMILL"
CUSTOMER = "IB Customer"
OTHER = "IB Other Customer"
TECH = "IB Tech"


def make_masters():
	frappe.set_user("Administrator")
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	for name in (CUSTOMER, OTHER):
		if not frappe.db.exists("Customer", name):
			frappe.get_doc({"doctype": "Customer", "customer_name": name}).insert()
	if not frappe.db.exists("Item", ITEM):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"has_serial_no": 1,
				"warranty_period": "365",
			}
		).insert()
	if not frappe.db.exists("Sales Person", TECH):
		frappe.get_doc({"doctype": "Sales Person", "sales_person_name": TECH}).insert()


def make_address(customer):
	return frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": f"{customer} Site",
			"address_type": "Shipping",
			"address_line1": "1 Gym Road",
			"city": "Austin",
			"country": "United States",
			"links": [{"link_doctype": "Customer", "link_name": customer}],
		}
	).insert()


def receive(serials):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"to_warehouse": SHELF,
			"items": [
				{
					"item_code": ITEM,
					"qty": len(serials),
					"basic_rate": 100,
					"t_warehouse": SHELF,
					"use_serial_batch_fields": 1,
					"serial_no": "\n".join(serials),
				}
			],
		}
	).insert().submit()


def deliver(serials, customer=CUSTOMER, posting_date=None):
	return (
		frappe.get_doc(
			{
				"doctype": "Delivery Note",
				"customer": customer,
				"company": COMPANY,
				"posting_date": posting_date or nowdate(),
				"set_warehouse": SHELF,
				"items": [
					{
						"item_code": ITEM,
						"qty": len(serials),
						"rate": 500,
						"warehouse": SHELF,
						"use_serial_batch_fields": 1,
						"serial_no": "\n".join(serials),
					}
				],
			}
		)
		.insert()
		.submit()
	)


def install(delivery, address, on=None):
	note = make_installation_note(delivery.name)
	note.inst_date = on or nowdate()
	note.territory = note.territory or "All Territories"
	note.customer_address = address
	note.insert()
	note.submit()
	return note


def unit(serial_no):
	return frappe.db.get_value(
		"Serial No",
		serial_no,
		["installed_at", "installation_date", "installation_note", "customer"],
		as_dict=True,
	)


class TestInstalledBaseLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_masters()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_the_serial_no_has_the_installation_fields_after_a_migrate(self):
		meta = frappe.get_meta("Serial No")
		self.assertEqual(
			[
				(meta.get_field(f).fieldtype, meta.get_field(f).options)
				for f in ("installed_at", "installation_date", "installation_note")
			],
			[("Link", "Address"), ("Date", None), ("Link", "Installation Note")],
		)

	def test_a_submitted_note_fills_the_unit_and_cancelling_it_clears_the_unit(self):
		address = make_address(CUSTOMER)
		receive(["IB-A1", "IB-A2"])
		delivery = deliver(["IB-A1", "IB-A2"])
		note = install(delivery, address.name, on=add_days(nowdate(), 1))
		for serial_no in ("IB-A1", "IB-A2"):
			self.assertEqual(
				unit(serial_no),
				{
					"installed_at": address.name,
					"installation_date": getdate(add_days(nowdate(), 1)),
					"installation_note": note.name,
					"customer": CUSTOMER,
				},
			)
		note.cancel()
		self.assertEqual(unit("IB-A1").installation_note, None)
		self.assertEqual(unit("IB-A1").installed_at, None)
		self.assertEqual(unit("IB-A1").customer, CUSTOMER)

	def test_a_return_to_stock_takes_the_installation_record_away(self):
		address = make_address(CUSTOMER)
		receive(["IB-B1"])
		delivery = deliver(["IB-B1"])
		install(delivery, address.name)
		returned = make_sales_return(delivery.name)
		returned.insert()
		returned.submit()
		self.assertEqual(
			unit("IB-B1"),
			{"installed_at": None, "installation_date": None, "installation_note": None, "customer": None},
		)

	def test_the_installed_base_lists_the_units_of_one_customer_with_their_coverage(self):
		address = make_address(CUSTOMER)
		receive(["IB-C1", "IB-C2", "IB-C3"])
		install(deliver(["IB-C1", "IB-C2"]), address.name)
		deliver(["IB-C3"], customer=OTHER)
		_columns, rows, _message = installed_base.execute({"customer": CUSTOMER})
		by_serial = {row["serial_no"]: row for row in rows}
		self.assertTrue({"IB-C1", "IB-C2"} <= set(by_serial))
		self.assertNotIn("IB-C3", by_serial)
		row = by_serial["IB-C1"]
		self.assertEqual(row["installed_at"], address.name)
		self.assertEqual(row["maintenance_status"], "Under Warranty")
		# The Item has no Warranty Terms, so its Warranty Period covers the whole unit: one row, no component.
		self.assertEqual(row["component"], "Whole unit")
		self.assertEqual(row["covered_until"], getdate(add_days(nowdate(), 365)))
		self.assertEqual(coverage.resolve("IB-C1").components[0].covered_until, row["covered_until"])
		_columns, others, _message = installed_base.execute({"customer": OTHER})
		self.assertEqual([row["serial_no"] for row in others if row["serial_no"] == "IB-C3"], ["IB-C3"])
		self.assertNotIn("IB-C1", [row["serial_no"] for row in others])
		self.assertEqual(installed_base.execute({"customer": CUSTOMER, "item_code": "NO-SUCH-ITEM"})[1], [])

	def test_the_service_history_lists_what_happened_to_a_unit_newest_first(self):
		address = make_address(CUSTOMER)
		receive(["IB-D1"])
		install(deliver(["IB-D1"]), address.name)
		claim = frappe.get_doc(
			{
				"doctype": "Warranty Claim",
				"customer": CUSTOMER,
				"serial_no": "IB-D1",
				"item_code": ITEM,
				"complaint": "Belt slips",
			}
		).insert()
		visit = frappe.get_doc(
			{
				"doctype": "Maintenance Visit",
				"customer": CUSTOMER,
				"mntc_date": add_days(nowdate(), 3),
				"maintenance_type": "Unscheduled",
				"completion_status": "Fully Completed",
				"purposes": [
					{
						"item_code": ITEM,
						"serial_no": "IB-D1",
						"service_person": TECH,
						"description": "Belt",
						"work_done": "Replaced belt",
					}
				],
			}
		).insert()
		_columns, rows, message = service_history.execute({"serial_no": "IB-D1"})
		self.assertEqual(
			[(row["kind"], row["doctype"]) for row in rows],
			[
				("Maintenance Visit", "Maintenance Visit"),
				("Warranty Claim", "Warranty Claim"),
				("Installed", "Installation Note"),
				("Coverage", "Warranty Coverage"),
				("Stock Out", "Delivery Note"),
				("Stock In", "Stock Entry"),
			],
		)
		by_kind = {row["kind"]: row for row in rows}
		self.assertEqual(by_kind["Maintenance Visit"]["name"], visit.name)
		self.assertEqual(by_kind["Maintenance Visit"]["detail"], "Replaced belt")
		self.assertEqual(by_kind["Warranty Claim"]["name"], claim.name)
		self.assertEqual(by_kind["Warranty Claim"]["detail"], "Belt slips")
		self.assertIn("IB Customer", message)
		self.assertIn("Whole unit covered until", message)

	def test_a_user_sees_only_the_events_of_documents_they_may_read(self):
		receive(["IB-E1"])
		deliver(["IB-E1"])
		frappe.get_doc(
			{
				"doctype": "Warranty Claim",
				"customer": CUSTOMER,
				"serial_no": "IB-E1",
				"item_code": ITEM,
				"complaint": "x",
			}
		).insert()
		email = "ib-stock@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "ib-stock",
					"send_welcome_email": 0,
					"roles": [{"role": "Stock User"}],
				}
			).insert()
		frappe.set_user(email)
		try:
			kinds = {event.kind for event in history.events_for("IB-E1")}
		finally:
			frappe.set_user("Administrator")
		self.assertNotIn("Warranty Claim", kinds)
		self.assertIn("Stock Out", kinds)
