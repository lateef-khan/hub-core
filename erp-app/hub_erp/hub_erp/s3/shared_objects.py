# License: MIT
"""Keeps the S3 object of a File that another File still uses.

With "delete from S3 on file delete" on, `erpnext_s3_integration` deletes the object at a File's
`file_url` when the File is deleted. It does not look for other Files with the same `file_url`, and
its keys are made from the file's name and content, so two Files can share one object: an amended
document copies its attachments, and one file attached twice gets one key. Deleting either File then
breaks the other.

The S3 app's source is not ours to edit, so `install()` wraps its File `on_trash` hook: when another
File still has the same `file_url`, the object stays. Frappe looks the hook up by its dotted name on
every delete, so the wrapper is what it calls. hooks.py runs `install()` before every web request and
every background job, and the site setup (site_setup/run.py) runs it before its first step.
"""

import functools

import frappe

_MARK = "_hub_erp_keeps_shared_objects"


def is_shared(file_doc) -> bool:
	"""True when a File other than `file_doc` has the same `file_url`."""
	return bool(frappe.db.exists("File", {"file_url": file_doc.file_url, "name": ("!=", file_doc.name)}))


def install() -> None:
	"""Makes the S3 app's File `on_trash` leave a shared object in the bucket. Safe to call again. Does
	nothing when the S3 app is not on this bench."""
	try:
		# The dotted import: no S3 app, or one with no `file_hooks`, raises ModuleNotFoundError, the one
		# error this skips (`from ... import file_hooks` raises a plain ImportError for the second).
		import erpnext_s3_integration.file_hooks as file_hooks  # noqa: PLR0402
	except ModuleNotFoundError:
		return
	original = file_hooks.on_trash
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def on_trash(file_doc, method):
		if file_doc.file_url and is_shared(file_doc):
			return
		original(file_doc, method)

	setattr(on_trash, _MARK, True)
	file_hooks.on_trash = on_trash
