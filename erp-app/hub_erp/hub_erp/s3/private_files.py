# License: MIT
"""Keeps a signed-out visitor from private files that live in S3."""

import frappe


@frappe.whitelist(allow_guest=True)  # nosemgrep
def get_file():
	"""Stands in for `erpnext_s3_integration.api.get_file` (`override_whitelisted_methods` in hooks.py).

	`/s3/<key>` reaches that method with `allow_guest`, and its test for a private file is
	`not frappe.session.user`. A visitor who is not signed in has the user "Guest", a non-empty string, so
	the test lets them through to a presigned link. This refuses a private file to Guest first, then hands
	over to the S3 app's own method, so everything else it does stays as it is. On a bench without the S3
	app, the method is not there: this answers 404.
	"""
	try:
		from erpnext_s3_integration.api import get_file as serve_file
	except ModuleNotFoundError:
		raise frappe.DoesNotExistError from None

	key = frappe.form_dict.get("key")
	user = frappe.session.user
	if key and (not user or user == "Guest"):
		is_private = frappe.db.get_value("File", {"file_url": f"/s3/{key}"}, "is_private")
		if is_private:
			raise frappe.PermissionError
	return serve_file()
