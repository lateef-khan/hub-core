# License: MIT
"""Checks of the usage job on a real ERP site, with numbers worked out by hand.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> set-config allow_tests true
    bench --site <site> run-tests --module hub_erp.usage.__tests__.test_live

The example is the design report's: 120 units leave the stock warehouse in the window, the item's lead time is
14 days and its Safety Stock is 10. Everything the tests make is rolled back at the end.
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
from frappe.utils import add_days, nowdate

from hub_erp.usage.job import recompute_usage

COMPANY = "Test Company"
SHELF = "Stores - TC"
TOP = "All Warehouses - TC"
ITEM = "UL-P1"


def settings(usage_days, cover_days, safety_days, add_lead_time_demand, mode="From usage"):
	for field, value in {
		"stock_warehouse": TOP,
		"usage_days": usage_days,
		"cover_days": cover_days,
		"safety_days": safety_days,
		"add_lead_time_demand": add_lead_time_demand,
		"reorder_mode": mode,
	}.items():
		frappe.db.set_single_value("Buying Settings", field, value)


def stock_entry(entry_type, quantity, days_ago, **warehouse):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": entry_type,
			"company": COMPANY,
			"posting_date": add_days(nowdate(), -days_ago),
			"set_posting_time": 1,
			"items": [{"item_code": ITEM, "qty": quantity, "basic_rate": 1, **warehouse}],
		}
	).insert().submit()


def reorder_row():
	return frappe.db.get_value(
		"Item Reorder",
		{"parent": ITEM, "material_request_type": "Purchase"},
		["warehouse", "warehouse_reorder_level", "warehouse_reorder_qty"],
		as_dict=True,
	)


class TestUsageLive(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_name": ITEM,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"lead_time_days": 14,
				"safety_stock": 10,
				"item_defaults": [{"company": COMPANY, "default_warehouse": SHELF}],
			}
		).insert()
		stock_entry("Material Receipt", 500, 400, t_warehouse=SHELF)
		stock_entry("Material Issue", 80, 40, s_warehouse=SHELF)
		stock_entry("Material Issue", 40, 5, s_warehouse=SHELF)

	def tearDown(self):
		frappe.db.rollback()

	def test_the_generic_defaults_give_erpnexts_report_level_and_a_30_day_order(self):
		settings(180, 30, 0, 1)
		recompute_usage()
		row = reorder_row()
		# 120 / 180 = 0.6667 a day. Level 0.6667 x 14 + 10 = 19.3333, quantity 0.6667 x 30 = 20.
		self.assertEqual(frappe.db.get_value("Item", ITEM, "daily_usage"), 0.666666667)
		self.assertEqual(
			(row.warehouse, row.warehouse_reorder_level, row.warehouse_reorder_qty), (SHELF, 19.333333333, 20)
		)

	def test_183_days_of_window_cover_and_safety_make_the_level_the_quantity_plus_the_safety_stock(self):
		settings(183, 183, 183, 0)
		recompute_usage()
		row = reorder_row()
		self.assertEqual(frappe.db.get_value("Item", ITEM, "daily_usage"), 0.655737705)
		self.assertEqual((row.warehouse_reorder_level, row.warehouse_reorder_qty), (130, 120))

	def test_the_window_ends_today_and_starts_n_minus_one_days_back(self):
		settings(40, 30, 0, 0)
		recompute_usage()
		# The issue 40 days ago is 40 days back: outside a window of 40 days (today and the 39 before it).
		self.assertEqual(frappe.db.get_value("Item", ITEM, "daily_usage"), 1.0)
		settings(41, 30, 0, 0)
		recompute_usage()
		self.assertEqual(frappe.db.get_value("Item", ITEM, "daily_usage"), 2.926829268)

	def test_in_the_erpnext_default_mode_the_usage_is_written_and_no_row_is(self):
		settings(180, 30, 0, 1, mode="Typed by hand")
		recompute_usage()
		self.assertEqual(frappe.db.get_value("Item", ITEM, "daily_usage"), 0.666666667)
		self.assertIsNone(reorder_row())

	def test_buying_settings_refuses_negative_safety_days_and_zero_days_of_window(self):
		for field, value in (("safety_days", -1), ("usage_days", 0), ("cover_days", 0)):
			settings(180, 30, 0, 1)
			buying = frappe.get_doc("Buying Settings")
			buying.set(field, value)
			with self.assertRaises(frappe.ValidationError):
				buying.save()
