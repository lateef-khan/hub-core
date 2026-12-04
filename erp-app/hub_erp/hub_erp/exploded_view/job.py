# License: MIT
"""The "Import from PDF" action of the Exploded View: it runs the import (`importer.run`) as a background job and
writes what it made on the record.

The job reads the PDF on the record's Drawing (PDF) field, and writes the drawing SVG and the motion PNG as
private files on the record, the page size, the callouts as hotspot rows for a person to check, and a report. A callout
a person has checked (the Checked box) is kept as it is when the import runs again; the other hotspots are replaced.
"""

import frappe
from erpnext.stock.get_item_details import get_default_bom
from frappe import _
from frappe.core.api.file import get_max_file_size
from frappe.utils.background_jobs import is_job_enqueued

from hub_erp.exploded_view import importer, orientation, rule, settings, view

EXPLODED_VIEW = "Exploded View"
FILE = "File"
JOB = "hub_erp.exploded_view.job.run_import"
TIMEOUT_SECONDS = 1800
EVENT = "exploded_view_import"


@frappe.whitelist()
def import_from_pdf(name: str) -> None:
	"""The "Import from PDF" button: queue the import of the view's PDF. The form hears when it is done (`EVENT`)."""
	doc = frappe.get_doc(EXPLODED_VIEW, name)
	doc.check_permission("write")
	if not doc.drawing:
		frappe.throw(_("Attach the PDF to Drawing (PDF), and save, first."))
	if not doc.drawing.lower().endswith(".pdf"):
		frappe.throw(_("Drawing (PDF) must be a PDF file."))
	job_id = f"{EVENT}::{name}"
	if is_job_enqueued(job_id):
		frappe.throw(_("An import of this drawing is already queued or running."))
	_set(name, import_status="Queued")
	frappe.enqueue(
		JOB,
		queue="long",
		timeout=TIMEOUT_SECONDS,
		job_id=job_id,
		deduplicate=True,
		enqueue_after_commit=True,
		name=name,
	)


def run_import(name: str) -> None:
	"""The background job. It runs as the user who pressed the button, so the save is checked against their rights."""
	_set(name, import_status="Running")
	frappe.db.commit()  # so the form shows "Running" while the import runs
	try:
		_import(frappe.get_doc(EXPLODED_VIEW, name))
	except Exception as error:  # noqa: BLE001 - any failure goes to the record and the Error Log, and the job ends
		frappe.db.rollback()
		frappe.log_error(title=f"Exploded View import failed: {name}")
		_set(name, import_status="Failed", import_report=_("The import failed: {0}").format(error))
	frappe.db.commit()
	frappe.publish_realtime(
		EVENT, {"name": name}, doctype=EXPLODED_VIEW, docname=name, user=frappe.session.user
	)


def _import(doc) -> None:
	source = _read_pdf(doc)
	field = settings.callout_field()
	known = _known_numbers(doc, field)
	# A File insert refuses a file over this size: the SVG must fit it.
	result = importer.run(
		source, known, max_svg_bytes=get_max_file_size(), chosen_turn=orientation.by_hand(doc.turn)
	)
	checked = [row for row in doc.hotspots if row.checked]
	fresh = importer.rows_beside(
		[{"x": row.x, "y": row.y, "w": row.w, "h": row.h} for row in checked], importer.to_rows(result)
	)
	doc.set("hotspots", checked)
	for row in fresh:
		doc.append("hotspots", row)
	doc.page_width, doc.page_height = round(result.width, 2), round(result.height, 2)
	# The way up the import found. A turn a person chose (`turn`) is left as it is: it wins in the viewer.
	doc.import_turn = result.turn
	_store(doc, "drawing_svg", f"{doc.name}.svg", result.svg.encode("utf-8"))
	_store(doc, "drawing_png", f"{doc.name}.png", result.png)
	doc.import_report = "\n".join(importer.describe(result, known, field))
	doc.import_status = "Done"
	doc.save()


def _read_pdf(doc) -> bytes:
	"""The bytes of the file on Drawing (PDF), from disk or from S3: `get_content` serves both. The user must be able to
	read every File row of that URL: saving a link to another record's private file makes a row the user owns, and the
	original row's permission must still decide. The framework turns a file that reads as text into a string unless it is
	given no encodings to try, and a PDF is bytes."""
	files = [
		frappe.get_doc(FILE, name)
		for name in frappe.get_all(
			FILE, filters={"file_url": doc.drawing}, pluck="name", order_by="creation desc"
		)
	]
	if not files:
		frappe.throw(_("The file {0} is not in the file list.").format(doc.drawing))
	if not all(frappe.has_permission(FILE, "read", doc=file) for file in files):
		frappe.throw(
			_(
				"This PDF is also attached to a record you cannot read. Ask an administrator to give you read "
				"access, or to run the import."
			),
			frappe.PermissionError,
		)
	return files[0].get_content(encodings=())


def hide_unreadable_drawing(doc) -> None:
	"""Runs on save, before the framework's attach hook (`attach_files_to_document`). That hook attaches an unattached File of
	the Drawing (PDF) URL to the view, and then the view's permission would let the user read a private file they could
	not read before. So when the user cannot read such a File, the hook sees no Drawing (PDF), and
	`exploded_view.show_drawing` puts it back after the hook. The File stays unattached, and `_read_pdf` refuses the
	import. A File row of the view's own is no way out: the framework serves a private URL to whoever can read any File row of
	it."""
	if not doc.drawing:
		return
	unattached = frappe.get_all(
		FILE,
		filters={
			"file_url": doc.drawing,
			"attached_to_doctype": None,
			"attached_to_name": None,
			"attached_to_field": None,
		},
		pluck="name",
	)
	if all(frappe.has_permission(FILE, "read", doc=frappe.get_doc(FILE, name)) for name in unattached):
		return
	doc.flags.hidden_drawing = doc.drawing
	doc.drawing = None


def _known_numbers(doc, field: str) -> set:
	"""The callout numbers of the BOM the view names (its Item's default BOM when it names none), as text."""
	bom = doc.bom or get_default_bom(doc.item)
	if not bom or not field:
		return set()
	if not frappe.has_permission(view.BOM, "read", doc=bom):
		frappe.throw(
			_(
				"You cannot read BOM {0}, so the callouts cannot be matched to it. Ask an administrator to give you "
				"read access to BOMs, or to run the import."
			).format(bom),
			frappe.PermissionError,
		)
	return set(rule.lines_by_callout(view.read_lines(bom, field), field))


def _store(doc, field: str, filename: str, content: bytes) -> None:
	"""Put `content` on `field` as a private file of the record, in place of the file an earlier import made."""
	for old in frappe.get_all(
		FILE,
		filters={
			"attached_to_doctype": EXPLODED_VIEW,
			"attached_to_name": doc.name,
			"attached_to_field": field,
		},
		pluck="name",
	):
		frappe.delete_doc(FILE, old, ignore_permissions=True, force=True)
	# A File insert, not `frappe.utils.file_manager.save_file`: that one calls a `write_file` hook the old way, and the
	# S3 app's hook takes only the File, so it fails for every new drawing.
	saved = frappe.get_doc(
		{
			"doctype": FILE,
			"file_name": filename,
			"attached_to_doctype": EXPLODED_VIEW,
			"attached_to_name": doc.name,
			"attached_to_field": field,
			"content": content,
			"is_private": 1,
		}
	)
	saved.insert(ignore_permissions=True)
	doc.set(field, saved.file_url)


def _set(name: str, **values) -> None:
	"""Write fields of the view straight to the database: a status is not an edit, so no version and no new modified time."""
	frappe.db.set_value(EXPLODED_VIEW, name, values, update_modified=False)
