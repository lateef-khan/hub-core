# License: MIT
"""Keeps the S3 object of a File that another File still uses.

With "delete from S3 on file delete" on, `erpnext_s3_integration` deletes the object at a File's
`file_url` when the File is deleted. It does not look for other Files with the same `file_url`, and
its keys are made from the file's name and content, so two Files can share one object: an amended
document copies its attachments, and one file attached twice gets one key. Deleting either File then
breaks the other.

The framework gives a new File the `file_url` of an old File with the same content (`File.save_file`), and on S3
the app says the object exists without looking. So an Exploded View import, whose drawing SVG is the
same each time and the same for twin drawings, shares one object between views. On 2026-10-23 a bulk
re-import on prod deleted each view's old SVG File and so deleted 8 objects that 27 views still used.

The S3 app's source is not ours to edit, so `install()` wraps its File `on_trash` hook: when another
File still has the same `file_url`, the object stays. The framework looks the hook up by its dotted name on
every delete, so the wrapper is what it calls. `KeepsSharedObject`, mixed into File by hooks.py,
runs `install()` before every File's `on_trash` hooks, so the wrapper is in place in every process
that deletes a File: a web request, a background job, `bench execute`, a console or a script.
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


class KeepsSharedObject:
	"""A mixin for File (`extend_doctype_class` in hooks.py): runs `install()` before the framework looks up the
	File's `on_trash` hooks."""

	def run_method(self, method, *args, **kwargs):
		if method == "on_trash":
			install()
		return super().run_method(method, *args, **kwargs)
