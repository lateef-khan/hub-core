# License: MIT
"""The "Import from PDF" action on a real ERP site, on the hand-written PDF of `pdfs.py`.

Skipped where the framework is not installed. On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.exploded_view.__tests__.test_live_import

OCR is a fake that reads a number for each box, and finds no words on the page picture, so the site needs no tesseract. Everything the tests make is rolled
back at the end.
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

from hub_erp.exploded_view import api, importer, job
from hub_erp.exploded_view.__tests__ import pdfs
from hub_erp.exploded_view.__tests__.test_live import CALLOUT_FIELD, make_bom, make_item, make_user, make_view

# What the fake reader "reads" for the box that starts at this height from the top (see pdfs.CALLOUTS).
READS = {24: "95", 44: "7", 64: "8", 84: "12"}


def fake_reader(paths, box, dpi=None, padding=None, digits_only=True):
	return READS[round(box[1])] if digits_only else ""


def private_file(file_name, content, doctype=None, name=None, field=None):
	"""A private File, inserted as the import job inserts its own (not with `file_manager.save_file`, which the S3
	app's `write_file` hook does not take)."""
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"attached_to_field": field,
			"content": content,
			"is_private": 1,
		}
	)
	return file.insert(ignore_permissions=True)


def make_imported_view(title, bom, content=None):
	"""An Exploded View with the PDF attached to its Drawing field."""
	doc = make_view(title, "XI-M1", bom=bom)
	saved = private_file(f"{title}.pdf", content or pdfs.make_pdf(), "Exploded View", doc.name, "drawing")
	doc.drawing = saved.file_url
	doc.save()
	return doc


def files_on(doc, field):
	return frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": "Exploded View",
			"attached_to_name": doc.name,
			"attached_to_field": field,
		},
		pluck="file_url",
	)


class TestImportLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Custom Field", {"dt": "BOM Item", "fieldname": CALLOUT_FIELD}):
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"dt": "BOM Item",
					"fieldname": CALLOUT_FIELD,
					"label": "XV Callout",
					"fieldtype": "Data",
				}
			).insert()
		for code in ("XI-BOLT", "XI-NUT", "XI-WASHER", "XI-M1"):
			make_item(code)
		# The BOM has 7 (a bolt), 8 (a nut and a washer under one callout) and 95 (a screw). The fake reader reads those,
		# and 12, which the BOM does not have.
		cls.bom = make_bom(
			"XI-M1", [("XI-BOLT", 2, "7"), ("XI-NUT", 4, "8"), ("XI-WASHER", 4, "8"), ("XI-NUT", 1, "95")]
		).name
		doc = frappe.get_doc("Exploded View Settings")
		doc.callout_field = CALLOUT_FIELD
		doc.save()

	def setUp(self):
		patcher = mock.patch.object(importer, "_tesseract_reader", fake_reader)
		patcher.start()
		self.addCleanup(patcher.stop)
		available = mock.patch.object(importer.ocr, "available", return_value=True)
		available.start()
		self.addCleanup(available.stop)
		words = mock.patch.object(importer.ocr, "read_words", return_value=[])
		words.start()
		self.addCleanup(words.stop)

	def test_the_import_makes_the_drawing_the_boxes_and_a_report(self):
		doc = make_imported_view("XI-1", self.bom)
		job._import(doc)
		doc = frappe.get_doc("Exploded View", "XI-1")
		assert doc.import_status == "Done"
		assert (doc.page_width, doc.page_height) == (200, 100)
		assert [(row.callout_number, row.x, row.y, row.checked) for row in doc.hotspots] == [
			("95", 20, 24, 0),
			("7", 20, 44, 0),
			("8", 20, 64, 0),
			("12", 20, 84, 0),
		]
		assert doc.drawing_svg.endswith(".svg") and doc.drawing_png.endswith(".png")
		svg = frappe.get_doc("File", {"file_url": doc.drawing_svg}).get_content(encodings=())
		assert svg.startswith(b"<svg") and b'viewBox="0 0 200 100"' in svg
		assert (
			frappe.get_doc("File", {"file_url": doc.drawing_png})
			.get_content(encodings=())
			.startswith(b"\x89PNG")
		)
		assert "Matched to BOM lines: 3 of 4 callouts (3 of the BOM's 3 numbers)." in doc.import_report
		assert "Not on the BOM (no line to match): 12 (1)." in doc.import_report

	def test_the_import_gives_each_hotspot_the_bom_lines_of_its_number(self):
		job._import(make_imported_view("XI-2", self.bom))
		spots = api.get_view("XI-2")["hotspots"]
		assert {spot["callout_number"]: len(spot["lines"]) for spot in spots} == {
			"95": 1,
			"7": 1,
			"8": 2,
			"12": 0,
		}
		assert [spot["anchors"] for spot in spots] == [[[50, 27]], [[50, 37]], [[50, 77]], []]

	def test_a_second_import_keeps_a_checked_callout_and_replaces_the_files(self):
		doc = make_imported_view("XI-3", self.bom)
		job._import(doc)
		doc = frappe.get_doc("Exploded View", "XI-3")
		doc.hotspots[1].callout_number = "7-1"
		doc.hotspots[1].checked = 1
		doc.save()
		job._import(frappe.get_doc("Exploded View", "XI-3"))
		doc = frappe.get_doc("Exploded View", "XI-3")
		assert [row.callout_number for row in doc.hotspots] == ["7-1", "95", "8", "12"]
		assert [row.checked for row in doc.hotspots] == [1, 0, 0, 0]
		assert len(files_on(doc, "drawing_svg")) == 1 and len(files_on(doc, "drawing_png")) == 1

	def test_a_pdf_with_a_network_path_in_front_of_its_header_can_be_attached_and_imported(self):
		"""Dyaco's PDFs begin with the path they were saved from. The framework's upload check could not read them."""
		path = b"\\\\192.168.71.3\\shelton2\\B1_Files\\XI-8.pdf"
		doc = make_imported_view("XI-8", self.bom, content=path + pdfs.make_pdf())
		job._import(doc)
		assert len(frappe.get_doc("Exploded View", "XI-8").hotspots) == 4

	def test_the_button_queues_the_import_and_a_view_with_no_pdf_is_refused(self):
		doc = make_imported_view("XI-4", self.bom)
		with mock.patch.object(frappe, "enqueue") as enqueue:
			job.import_from_pdf(doc.name)
		assert enqueue.call_args.args == (job.JOB,) and enqueue.call_args.kwargs["name"] == doc.name
		assert frappe.db.get_value("Exploded View", doc.name, "import_status") == "Queued"
		with (
			mock.patch.object(job, "is_job_enqueued", return_value=True),
			self.assertRaises(frappe.ValidationError),
		):
			job.import_from_pdf(doc.name)  # already queued
		make_view("XI-5", "XI-M1")
		with self.assertRaises(frappe.ValidationError):
			job.import_from_pdf("XI-5")

	def test_a_status_left_running_by_a_job_that_died_does_not_block_a_new_import(self):
		doc = make_imported_view("XI-9", self.bom)
		frappe.db.set_value("Exploded View", doc.name, "import_status", "Running")
		with mock.patch.object(frappe, "enqueue") as enqueue:
			job.import_from_pdf(doc.name)
		assert enqueue.called

	def test_a_drawing_that_links_to_a_private_file_the_user_cannot_read_is_not_read(self):
		"""Saving the link makes a File row on the view that the user owns. The first row's permission still decides."""
		secret = private_file("XI-secret.pdf", pdfs.make_pdf())
		make_view("XI-11", "XI-M1", bom=self.bom)
		make_user("xi-editor@example.com", "Item Manager")
		try:
			frappe.set_user("xi-editor@example.com")
			doc = frappe.get_doc("Exploded View", "XI-11")
			doc.drawing = secret.file_url
			doc.save()
			with mock.patch.object(frappe.db, "commit"), mock.patch.object(frappe.db, "rollback"):
				job.run_import("XI-11")
		finally:
			frappe.set_user("Administrator")
		doc = frappe.get_doc("Exploded View", "XI-11")
		assert doc.drawing == secret.file_url
		assert not doc.hotspots and not doc.drawing_svg and not doc.drawing_png
		assert doc.import_status == "Failed"
		assert doc.import_report == (
			"The import failed: This PDF is also attached to a record you cannot read. Ask an administrator to "
			"give you read access, or to run the import."
		)

	def test_an_editor_who_cannot_read_the_bom_gets_the_reason(self):
		# Its own PDF bytes: the framework gives equal private files one URL, and the "secret" file of another test in this class
		# has the bytes of pdfs.make_pdf(). The strict file rule would then refuse this import for that reason, not the BOM.
		doc = make_imported_view("XI-12", self.bom, content=pdfs.make_pdf(pdfs.CALLOUTS + "\n% for XI-12"))
		make_user("xi-editor@example.com", "Item Manager")
		try:
			frappe.set_user("xi-editor@example.com")
			with mock.patch.object(frappe.db, "commit"), mock.patch.object(frappe.db, "rollback"):
				job.run_import(doc.name)
		finally:
			frappe.set_user("Administrator")
		doc = frappe.get_doc("Exploded View", "XI-12")
		assert not doc.hotspots and not doc.drawing_svg and not doc.drawing_png
		assert doc.import_status == "Failed"
		assert doc.import_report == (
			f"The import failed: You cannot read BOM {self.bom}, so the callouts cannot be matched to it. Ask an "
			"administrator to give you read access to BOMs, or to run the import."
		)

	def test_staff_who_cannot_change_the_view_cannot_start_the_import(self):
		doc = make_imported_view("XI-6", self.bom)
		make_user("xi-reader@example.com", "Sales User")
		try:
			frappe.set_user("xi-reader@example.com")
			with self.assertRaises(frappe.PermissionError):
				job.import_from_pdf(doc.name)
		finally:
			frappe.set_user("Administrator")

	def test_a_pdf_the_importer_cannot_read_leaves_the_status_failed_with_the_reason(self):
		"""A PDF with no pages: the framework takes the file, and the importer cannot make a drawing from it."""
		no_pages = pdfs.make_pdf().replace(b"/Kids [3 0 R] /Count 1", b"/Kids [] /Count 0")
		doc = make_imported_view("XI-7", self.bom, content=no_pages)
		# The job commits and rolls back its own work; here that would end the test's own rollback.
		with mock.patch.object(frappe.db, "commit"), mock.patch.object(frappe.db, "rollback"):
			job.run_import(doc.name)
		doc = frappe.get_doc("Exploded View", "XI-7")
		assert doc.import_status == "Failed"
		assert doc.import_report.startswith("The import failed:")
