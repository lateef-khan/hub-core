# License: MIT

import hashlib

import frappe


def ensure_logo_file(file_name: str, content: bytes) -> str:
	"""The `file_url` of the public File that holds the logo. Makes the File when there is none.

	Saving a setting attaches more File rows to the logo, so a File is found by its content, not by what
	it is attached to. It is not found by name: the framework stores the file as `acme-logo4343a0.png`, with
	the end of the content hash added, so a search for `acme-logo.png` never matches. The framework itself
	treats public Files with the same hash as one file. A second run finds the File and makes nothing,
	and so never uploads to S3 again.
	"""
	file_url = frappe.db.get_value(
		"File",
		{"is_private": 0, "content_hash": hashlib.md5(content, usedforsecurity=False).hexdigest()},
		"file_url",
		order_by="creation",
	)
	if file_url:
		return file_url
	logo = frappe.get_doc(
		{"doctype": "File", "file_name": file_name, "content": content, "is_private": 0}
	).insert()
	# Read it back: with the S3 app on, its before_insert hook has rewritten file_url to /s3/<key>.
	return frappe.db.get_value("File", logo.name, "file_url")
