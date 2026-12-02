# License: MIT
"""Lets the framework take a drawing PDF that has text in front of its header.

Dyaco's drawing PDFs begin with the network path they were saved from, and then `%PDF-1.6`. PDF readers accept that:
the header may be anywhere in the first 1024 bytes. But the framework's check for JavaScript on upload (`File.check_content`,
with pypdf) reads the offsets in the file from the start of the bytes, so it cannot find the Root object, and the
upload fails with "Cannot find Root object in pdf". Both Dyaco drawings tried failed, and so does the "Import from
PDF" action, which needs the PDF attached.

This class is mixed into File (`extend_doctype_class` in hooks.py). It runs the same check on the bytes from the
header on, which pypdf reads. The file is saved as it was uploaded. A PDF with no text in front is checked as before.
"""

import frappe
from frappe import _

HEADER = b"%PDF-"
# A PDF reader looks for the header in this many bytes.
HEADER_WINDOW = 1024


class PdfWithTextInFront:
	"""A mixin for File: `check_content` for a PDF that has text before its header."""

	def check_content(self):
		content = getattr(self, "_content", None)
		start = content.find(HEADER, 0, HEADER_WINDOW) if isinstance(content, bytes) else -1
		if self.file_type == "PDF" and start > 0:
			from frappe.utils.pdf import pdf_contains_js

			if pdf_contains_js(content[start:]):
				frappe.throw(_("This PDF cannot be uploaded as it contains unsafe content."))
			return
		return super().check_content()
