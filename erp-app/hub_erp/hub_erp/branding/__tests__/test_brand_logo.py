# License: MIT

import hashlib
from unittest import mock

from hub_erp.branding import brand_logo

CONTENT = b"png bytes"


def test_a_logo_already_on_the_site_is_found_by_its_content_and_not_made_again():
	# The framework stores the logo as acme-logo4343a0.png, so a search by the name acme-logo.png finds nothing.
	with mock.patch.object(brand_logo, "frappe") as frappe:
		frappe.db.get_value.return_value = "/files/acme-logo4343a0.png"
		assert brand_logo.ensure_logo_file("acme-logo.png", CONTENT) == "/files/acme-logo4343a0.png"
	frappe.db.get_value.assert_called_once_with(
		"File",
		{"is_private": 0, "content_hash": hashlib.md5(CONTENT).hexdigest()},
		"file_url",
		order_by="creation",
	)
	frappe.get_doc.assert_not_called()


def test_a_new_logo_is_made_public_and_its_url_is_read_back():
	with mock.patch.object(brand_logo, "frappe") as frappe:
		frappe.db.get_value.side_effect = [None, "/s3/abc/acme-logo.png"]
		frappe.get_doc.return_value.insert.return_value.name = "file-1"
		assert brand_logo.ensure_logo_file("acme-logo.png", CONTENT) == "/s3/abc/acme-logo.png"
	frappe.get_doc.assert_called_once_with(
		{"doctype": "File", "file_name": "acme-logo.png", "content": CONTENT, "is_private": 0}
	)
	assert frappe.db.get_value.call_args.args == ("File", "file-1", "file_url")
