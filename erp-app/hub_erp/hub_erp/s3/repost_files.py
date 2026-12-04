# License: MIT
"""Keeps the data file of a Repost Item Valuation on the site's disk, also when attachments go to S3.

The ERP's repost job keeps its progress in a gzipped JSON File on the repost's `reposting_data_file` field
(`erpnext.stock.stock_ledger.create_json_gz_file`). It makes that File once, then writes each new state with
`open(file_doc.get_full_path(), "wb")`. For a File on S3, the S3 app's `get_full_path` gives back the `/s3/<key>` URL,
which is no path on the disk, so the write raises FileNotFoundError and the repost fails: with S3 attachments on, an
entry backdated before a later one left its Repost Item Valuation Failed. The ERP's own way out covers only another S3
app (`/frappe_s3_attachment.` in the URL).

The file is the repost's working state, and the ERP deletes it when the repost completes. So it stays on the disk, as
on a site with no S3, and the ERP reads and writes it there. `install()` wraps the S3 app's File `before_insert` so it
leaves such a File alone; every other File still goes to S3. The framework looks the hook up by its dotted name on
every insert, so the wrapper is what it calls. `KeepsRepostDataLocal`, mixed into File by hooks.py, runs `install()`
before every File's `before_insert` hooks, so the wrapper is in place in the background job that reposts.
"""

import functools

_MARK = "_hub_erp_keeps_repost_data_local"
REPOST_DOCTYPE = "Repost Item Valuation"
REPOST_FIELD = "reposting_data_file"


def is_repost_data(file_doc) -> bool:
	"""True when `file_doc` is the data file of a Repost Item Valuation."""
	return (
		getattr(file_doc, "attached_to_doctype", None) == REPOST_DOCTYPE
		and getattr(file_doc, "attached_to_field", None) == REPOST_FIELD
	)


def install() -> None:
	"""Makes the S3 app's File `before_insert` leave a repost data file on the disk. Safe to call again. Does nothing
	when the S3 app is not on this bench."""
	try:
		# The dotted import: no S3 app, or one with no `file_hooks`, raises ModuleNotFoundError, the one
		# error this skips (`from ... import file_hooks` raises a plain ImportError for the second).
		import erpnext_s3_integration.file_hooks as file_hooks  # noqa: PLR0402
	except ModuleNotFoundError:
		return
	original = file_hooks.before_insert
	if getattr(original, _MARK, False):
		return

	@functools.wraps(original)
	def before_insert(file_doc, method):
		if is_repost_data(file_doc):
			return
		original(file_doc, method)

	setattr(before_insert, _MARK, True)
	file_hooks.before_insert = before_insert


class KeepsRepostDataLocal:
	"""A mixin for File (`extend_doctype_class` in hooks.py): runs `install()` before the framework looks up the
	File's `before_insert` hooks."""

	def run_method(self, method, *args, **kwargs):
		if method == "before_insert":
			install()
		return super().run_method(method, *args, **kwargs)
