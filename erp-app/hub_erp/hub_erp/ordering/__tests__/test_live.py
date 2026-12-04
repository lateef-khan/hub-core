# License: MIT
"""Checks of the ordering job on a real ERP site, with numbers worked out by hand.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> set-config allow_tests true
    bench --site <site> run-tests --module hub_erp.ordering.__tests__.test_live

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
from frappe.utils import getdate, nowdate

from hub_erp.ordering.job import make_group_drafts

COMPANY = "Test Company"
SHELF = "Stores - TC"
TOP = "All Warehouses - TC"
GROUP = "OL Group"
SUPPLIER = "OL Supplier"


def make_item(code, level=60, quantity=60):
	"""A stock Item bought from OL Supplier, with an Item Reorder row on the shelf."""
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": "All Item Groups",
			"stock_uom": "Nos",
			"is_stock_item": 1,
			"item_defaults": [{"company": COMPANY, "default_supplier": SUPPLIER}],
			"reorder_levels": [
				{
					"warehouse": SHELF,
					"warehouse_reorder_level": level,
					"warehouse_reorder_qty": quantity,
					"material_request_type": "Purchase",
				}
			],
		}
	).insert()


def set_reorder(code, level, quantity):
	"""What the usage job does when the demand of a part grows."""
	item = frappe.get_doc("Item", code)
	item.reorder_levels[0].warehouse_reorder_level = level
	item.reorder_levels[0].warehouse_reorder_qty = quantity
	item.save()


def indented(code):
	return frappe.db.get_value("Bin", {"item_code": code, "warehouse": SHELF}, "indented_qty")


def receive(code, quantity):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"items": [{"item_code": code, "qty": quantity, "basic_rate": 1, "t_warehouse": SHELF}],
		}
	).insert().submit()


CALLS = []


def leave_out_the_first_part(parts):
	"""A company's rule, listed under the hook `hub_erp_order_exclusions` by the tests below."""
	CALLS.append([part.item_code for part in parts])
	return ["OL-P1"]


def with_company_rule(*paths):
	real = frappe.get_hooks
	return mock.patch.object(
		frappe,
		"get_hooks",
		side_effect=lambda hook=None, *args, **kwargs: (
			list(paths) if hook == "hub_erp_order_exclusions" else real(hook, *args, **kwargs)
		),
	)


def quantities(order):
	return [(row.item_code, row.qty) for row in frappe.get_doc("Purchase Order", order).items]


class TestOrderingLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Supplier Group", GROUP):
			frappe.get_doc({"doctype": "Supplier Group", "supplier_group_name": GROUP}).insert()
		if not frappe.db.exists("Supplier", SUPPLIER):
			frappe.get_doc(
				{"doctype": "Supplier", "supplier_name": SUPPLIER, "supplier_group": GROUP}
			).insert()
		frappe.db.set_single_value("Buying Settings", "stock_warehouse", TOP)
		frappe.db.set_single_value("Stock Settings", "auto_indent", 0)
		# The ERP's own default. The setup wizard turns it on, so a site that ran the wizard hides the bug.
		frappe.db.set_single_value("Buying Settings", "allow_multiple_items", 0)

	def tearDown(self):
		frappe.db.rollback()

	def run_job(self):
		return make_group_drafts(GROUP, getdate(nowdate()))

	def test_a_part_that_is_due_again_before_the_draft_is_sent_grows_its_row_and_gets_no_second_one(self):
		make_item("OL-P1")
		first_run = self.run_job()
		(first,) = first_run.purchase_orders
		(request,) = first_run.material_requests
		self.assertEqual(quantities(first), [("OL-P1", 60)])
		# The usage job raised the part's numbers: 60 on the way is now below the order point of 100.
		set_reorder("OL-P1", level=100, quantity=80)
		second_run = self.run_job()
		self.assertEqual(second_run.purchase_orders, (first,))
		self.assertEqual(second_run.material_requests, ())
		self.assertEqual(quantities(first), [("OL-P1", 140)])
		self.assertEqual(frappe.db.count("Purchase Order", {"supplier": SUPPLIER, "docstatus": 0}), 1)
		# The row came from the first run's Material Request line, so that line grew with it.
		line = frappe.db.get_value(
			"Material Request Item", {"parent": request}, ["qty", "stock_qty", "ordered_qty"], as_dict=True
		)
		self.assertEqual((line.qty, line.stock_qty, line.ordered_qty), (140, 140, 0))
		self.assertEqual(indented("OL-P1"), 140)
		self.assertEqual(frappe.db.get_value("Material Request", request, "per_ordered"), 0)
		self.assertEqual(
			frappe.get_all(
				"Comment", filters={"reference_name": request, "comment_type": "Comment"}, pluck="content"
			),
			[
				f"The ordering job raised the line of OL-P1 from 60.0 to 140.0 to match the draft Purchase Order {first}."
			],
		)
		# The grown draft can be submitted, which the ERP refuses when the Material Request line stays at 60.
		frappe.get_doc("Purchase Order", first).submit()
		self.assertEqual(frappe.db.get_value("Material Request", request, "status"), "Ordered")
		self.assertEqual(indented("OL-P1"), 0)

	def test_a_part_the_draft_does_not_hold_yet_is_added_as_a_row_next_to_the_grown_one(self):
		make_item("OL-P1")
		(first,) = self.run_job().purchase_orders
		set_reorder("OL-P1", level=100, quantity=80)
		make_item("OL-P2", level=10, quantity=25)
		run = self.run_job()
		self.assertEqual(run.purchase_orders, (first,))
		self.assertEqual(sorted(quantities(first)), [("OL-P1", 140), ("OL-P2", 25)])
		# Only the new part is in the new Material Request.
		(request,) = run.material_requests
		self.assertEqual(
			frappe.get_all("Material Request Item", {"parent": request}, pluck="item_code"), ["OL-P2"]
		)

	def test_a_row_typed_by_hand_grows_the_same_way_and_no_Material_Request_is_touched(self):
		make_item("OL-P1")
		draft = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": SUPPLIER,
				"company": COMPANY,
				"schedule_date": nowdate(),
				"items": [{"item_code": "OL-P1", "qty": 30, "rate": 1, "warehouse": SHELF}],
			}
		).insert()
		requests_before = frappe.db.count("Material Request")
		# 30 on a draft is 30 short of the order point of 60: the quantity is the row's 60.
		run = self.run_job()
		self.assertEqual(run.purchase_orders, (draft.name,))
		self.assertEqual(run.material_requests, ())
		self.assertEqual(quantities(draft.name), [("OL-P1", 90)])
		self.assertEqual(frappe.db.count("Material Request"), requests_before)
		frappe.get_doc("Purchase Order", draft.name).submit()

	def test_a_level_above_the_quantity_orders_back_up_to_the_level_like_erpnexts_own_reorder(self):
		"""The design report's example: level 50, quantity 20, 5 in stock. The ERP orders max(20, 50 - 5) = 45."""
		make_item("OL-P1", level=50, quantity=20)
		receive("OL-P1", 5)
		(order,) = self.run_job().purchase_orders
		self.assertEqual(quantities(order), [("OL-P1", 45)])

	def test_a_company_rule_is_called_once_with_the_due_parts_and_the_part_it_names_is_left_out(self):
		make_item("OL-P1")
		make_item("OL-P2")
		make_item("OL-P3")
		receive("OL-P3", 60)
		CALLS.clear()
		with with_company_rule("hub_erp.ordering.__tests__.test_live.leave_out_the_first_part"):
			(order,) = self.run_job().purchase_orders
		# P3 is not due (60 in stock), so the rule never sees it.
		self.assertEqual(CALLS, [["OL-P1", "OL-P2"]])
		self.assertEqual(quantities(order), [("OL-P2", 60)])
		self.assertEqual(indented("OL-P1"), None)
