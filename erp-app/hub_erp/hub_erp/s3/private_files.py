# License: MIT
"""Keeps a user from a private file in S3 that the framework does not let them read."""

import frappe


@frappe.whitelist(allow_guest=True)  # nosemgrep
def get_file():
	"""Stands in for `erpnext_s3_integration.api.get_file` (`override_whitelisted_methods` in hooks.py).

	`/s3/<key>` reaches that method with `allow_guest`, and its test for a private file is
	`not frappe.session.user`. Guest is a non-empty string, and so is every signed-in user, so the test lets
	anyone with the link through to a presigned link. This refuses a private file first unless the framework's
	File read rule (`frappe.has_permission`) lets the user read it: Administrator, the File's owner, a user
	it is shared with, or a user who can read the record it is attached to. Guest has no File read role, so
	Guest is refused. Several Files can share one `/s3/` URL (`shared_objects.py`), so, like the framework's own
	`/private/files` check, one of them the user can read is enough, and a public one is open to all.
	Then it hands over to the S3 app's own method, so everything else it does stays as it is. On a bench
	without the S3 app, the method is not there: this answers 404.
	"""
	try:
		from erpnext_s3_integration.api import get_file as serve_file
	except ModuleNotFoundError:
		raise frappe.DoesNotExistError from None

	key = frappe.form_dict.get("key")
	if key:
		files = frappe.get_all("File", filters={"file_url": f"/s3/{key}"}, fields=["name", "is_private"])
		if (
			files
			and all(file.is_private for file in files)
			and not any(
				frappe.has_permission("File", "read", doc=frappe.get_doc("File", file.name)) for file in files
			)
		):
			raise frappe.PermissionError
	return serve_file()
