# License: MIT
"""A backdated stock entry's Repost Item Valuation on a real ERP site with attachments on S3.

Skipped where the framework is not installed, and where the S3 app is not on the site or S3 Integration Settings
names no bucket. On a test site (`erp-app/test-site/test-site.sh`) with a bucket, such as a MinIO container on the
site's network, set in S3 Integration Settings (endpoint, bucket, keys, path style):

    bench --site <site> set-config allow_tests true
    bench --site <site> run-tests --module hub_erp.s3.__tests__.test_live_repost_files

The test turns S3 attachments on itself. The receipts are the release check's: 5 at 10 today, then 2 at 20 three
days ago, so the ledger reads 2 at 20, then 7 at 90 / 7. Everything the test makes in the database is rolled back at
the end.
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

from hub_erp.s3.bucket import s3_app_installed

COMPANY = "Test Company"
SHELF = "Stores - TC"
ITEM = "S3R-PART"


def receipt(quantity, rate, days_ago):
	entry = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"posting_date": add_days(nowdate(), -days_ago),
			"set_posting_time": 1,
			"items": [{"item_code": ITEM, "qty": quantity, "basic_rate": rate, "t_warehouse": SHELF}],
		}
	)
	entry.insert().submit()
	return entry


class TestRepostWithS3Live(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not s3_app_installed() or not frappe.db.get_single_value("S3 Integration Settings", "bucket_name"):
			raise unittest.SkipTest("needs the S3 app on the site and a bucket in S3 Integration Settings")
		frappe.set_user("Administrator")
		frappe.db.set_single_value("S3 Integration Settings", "enable_attachments_s3", 1)
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": ITEM,
				"item_name": ITEM,
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert()

	def test_a_backdated_receipt_reposts_the_later_one(self):
		# Proof the site sends attachments to the bucket: a File of a record goes to S3.
		attachment = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "s3r-note.txt",
				"attached_to_doctype": "Item",
				"attached_to_name": ITEM,
				"content": b"S3 on",
				"is_private": 1,
			}
		).insert()
		self.assertTrue(attachment.file_url.startswith("/s3/"))
		attachment.delete()

		receipt(5, 10, days_ago=0)
		receipt(2, 20, days_ago=3)

		# On a test site the ERP reposts while the entry is submitted, and raises what the repost raises. With the ERP's
		# default item-based reposting (Stock Reposting Settings), the repost names the item and warehouse, not the entry.
		repost = frappe.get_all(
			"Repost Item Valuation", filters={"item_code": ITEM, "warehouse": SHELF}, pluck="status"
		)
		self.assertEqual(repost, ["Completed"])

		ledger = frappe.get_all(
			"Stock Ledger Entry",
			filters={"item_code": ITEM, "is_cancelled": 0},
			fields=["qty_after_transaction", "valuation_rate"],
			order_by="posting_datetime, creation",
		)
		self.assertEqual(
			[(row.qty_after_transaction, round(row.valuation_rate, 3)) for row in ledger],
			[(2, 20), (7, 12.857)],
		)
