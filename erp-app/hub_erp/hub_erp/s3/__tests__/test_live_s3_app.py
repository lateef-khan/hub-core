# License: MIT
"""Files on S3 with the S3 app's `write_file` hooks, on a real ERP site with a bucket.

Skipped where the framework is not installed, and where the S3 app is not on the site or S3 Integration Settings
names no bucket. On a test site (`erp-app/test-site/test-site.sh`) with a bucket, such as a MinIO container on the
site's network, set in S3 Integration Settings (endpoint, bucket, keys, path style):

    bench --site <site> set-config allow_tests true
    bench --site <site> run-tests --module hub_erp.s3.__tests__.test_live_s3_app

The test turns S3 attachments and "delete from S3 on file delete" on itself, and runs `object_acl.install()` as the
request and job hooks do. Everything it makes in the database is rolled back at the end; the objects it uploads stay
in the bucket. The repost and the Exploded View import have their own live tests (`test_live_repost_files`,
`exploded_view.__tests__.test_live_import`).
"""

import os
import unittest
from types import SimpleNamespace
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.purchasing import send_to_supplier
from hub_erp.purchasing.types.recipients import Recipients
from hub_erp.s3 import object_acl
from hub_erp.s3.bucket import s3_app_installed

COMPANY = "Test Company"
SHELF = "Stores - TC"
ITEMS = ("S3L-A", "S3L-B")
SUPPLIER = "S3L Supplier"
OWNER = "s3l-owner@example.com"
OTHER = "s3l-other@example.com"


def make_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": "Stock User"}],
			}
		).insert(ignore_permissions=True)


def new_file(file_name, content, doctype=None, name=None, is_private=1):
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"content": content,
			"is_private": is_private,
		}
	).insert(ignore_permissions=True)


def unique(text):
	"""Content no other File has, so the framework makes a new object for it."""
	return f"{text} {os.urandom(8).hex()}".encode()


class WithPoTemplate:
	"""The framework, as `send_to_supplier` sees it, with a Default Email Template on Purchase Order."""

	def __getattr__(self, name):
		return getattr(frappe, name)

	def get_meta(self, doctype, *args, **kwargs):
		if doctype == "Purchase Order":
			return SimpleNamespace(default_email_template="S3L")
		return frappe.get_meta(doctype, *args, **kwargs)


def serve_as(user, file_url):
	"""What `/s3/<key>` answers `user`: the status of the S3 app's response, or 403 when it refuses."""
	from erpnext_s3_integration.api import get_file_response

	frappe.set_user(user)
	try:
		return get_file_response(file_url.removeprefix("/s3/")).status_code
	except frappe.PermissionError:
		return 403
	finally:
		frappe.set_user("Administrator")


class TestS3AppLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if not s3_app_installed() or not frappe.db.get_single_value("S3 Integration Settings", "bucket_name"):
			raise unittest.SkipTest("needs the S3 app on the site and a bucket in S3 Integration Settings")
		frappe.set_user("Administrator")
		frappe.db.set_single_value("S3 Integration Settings", "enable_attachments_s3", 1)
		frappe.db.set_single_value("S3 Integration Settings", "delete_from_s3_on_file_delete", 1)
		object_acl.install()
		for code in ITEMS:
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": code,
					"item_group": "All Item Groups",
					"stock_uom": "Nos",
					"is_stock_item": 1,
				}
			).insert()
		make_user(OWNER)
		make_user(OTHER)

	def on_s3(self, file_url):
		from botocore.exceptions import ClientError
		from erpnext_s3_integration.s3_client import S3Client

		client = S3Client()
		try:
			client.client.head_object(Bucket=client.bucket_name, Key=file_url.removeprefix("/s3/"))
		except ClientError as error:
			if error.response["Error"]["Code"] in ("404", "NoSuchKey"):
				return False
			raise
		return True

	def test_an_upload_goes_to_s3_under_a_random_key_with_no_copy_on_the_disk(self):
		upload = new_file("s3l-upload.txt", unique("upload"), "Item", ITEMS[0])

		self.assertTrue(upload.file_url.startswith("/s3/private/"))
		self.assertNotEqual(upload.file_url, "/s3/private/s3l-upload.txt")
		self.assertTrue(self.on_s3(upload.file_url))
		for name in ("s3l-upload.txt", upload.file_name):
			self.assertFalse(os.path.exists(frappe.get_site_path("private", "files", name)))

	def test_a_shared_object_stays_until_its_last_file_is_deleted(self):
		content = unique("shared")
		first = new_file("s3l-shared.txt", content, "Item", ITEMS[0])
		second = new_file("s3l-shared.txt", content, "Item", ITEMS[1])
		self.assertEqual(first.file_url, second.file_url)

		frappe.delete_doc("File", first.name, ignore_permissions=True)
		frappe.db.after_commit.run()
		self.assertTrue(self.on_s3(second.file_url))

		frappe.delete_doc("File", second.name, ignore_permissions=True)
		frappe.db.after_commit.run()
		self.assertFalse(self.on_s3(second.file_url))

	def test_send_to_supplier_attaches_the_workbook_on_s3(self):
		frappe.get_doc(
			{"doctype": "Supplier", "supplier_name": SUPPLIER, "supplier_group": "All Supplier Groups"}
		).insert()
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": SUPPLIER,
				"company": COMPANY,
				"schedule_date": add_days(nowdate(), 7),
				"items": [{"item_code": ITEMS[0], "qty": 3, "rate": 10, "warehouse": SHELF}],
			}
		).insert()

		# The email: no outgoing account, recipients or template on a test site. The workbook's File is real.
		with (
			mock.patch.object(send_to_supplier, "make") as make,
			mock.patch.object(
				send_to_supplier, "supplier_recipients", return_value=Recipients(to=("s@example.com",), cc=())
			),
			mock.patch.object(
				send_to_supplier,
				"get_email_template",
				return_value={"subject": "PO", "message": "PO", "use_html": 0},
			),
			mock.patch.object(send_to_supplier, "frappe", WithPoTemplate()),
		):
			send_to_supplier.send_to_supplier(po.name)

		(attachment,) = make.call_args.kwargs["attachments"]
		file_url = frappe.db.get_value("File", attachment, "file_url")
		self.assertTrue(file_url.startswith("/s3/private/"))
		self.assertTrue(self.on_s3(file_url))

	def test_s3_serves_a_private_file_to_its_owner_only_and_a_public_file_to_guest(self):
		frappe.set_user(OWNER)
		owned = new_file("s3l-owned.txt", unique("owned"))
		frappe.set_user("Administrator")
		public = new_file("s3l-public.txt", unique("public"), is_private=0)

		self.assertEqual(serve_as("Guest", owned.file_url), 403)
		self.assertEqual(serve_as(OTHER, owned.file_url), 403)
		self.assertEqual(serve_as(OWNER, owned.file_url), 302)
		self.assertEqual(serve_as("Guest", public.file_url), 302)

	def test_making_a_file_public_sends_no_object_acl_and_opens_it_to_guest(self):
		from erpnext_s3_integration.s3_client import S3Client

		file = new_file("s3l-toggle.txt", unique("toggle"))
		acl_calls = []
		setup = S3Client.setup_client

		def recording_setup(client):
			setup(client)
			client._client.meta.events.register(
				"before-call.s3.PutObjectAcl", lambda **kwargs: acl_calls.append(kwargs)
			)

		with mock.patch.object(S3Client, "setup_client", recording_setup):
			file.reload()
			file.is_private = 0
			file.save(ignore_permissions=True)

		self.assertEqual(acl_calls, [])
		self.assertEqual(serve_as("Guest", file.file_url), 302)
