# License: MIT
"""The File check for a PDF that has text in front of its header."""

from unittest import mock

import pytest

from hub_erp.exploded_view import pdf_file
from hub_erp.exploded_view.__tests__ import pdfs

PATH = b"\\\\192.168.71.3\\shelton2\\B1_Files\\GT85-YT101-01-X.pdf"


class Core:
	"""What File does when there is no text in front of the header: the framework's own check."""

	checked_by_frappe = False

	def check_content(self):
		self.checked_by_frappe = True


class File(pdf_file.PdfWithTextInFront, Core):
	def __init__(self, content, file_type="PDF"):
		self._content = content
		self.file_type = file_type


@pytest.fixture
def scan():
	with mock.patch("frappe.utils.pdf.pdf_contains_js", create=True, return_value=False) as scan:
		yield scan


def test_the_check_reads_the_bytes_from_the_header_on(scan):
	File(PATH + pdfs.make_pdf()).check_content()
	scan.assert_called_once_with(pdfs.make_pdf())


def test_a_pdf_with_text_in_front_that_holds_javascript_is_refused(scan):
	scan.return_value = True
	with (
		mock.patch.object(pdf_file.frappe, "throw", side_effect=ValueError) as throw,
		pytest.raises(ValueError),
	):
		File(PATH + pdfs.make_pdf()).check_content()
	assert throw.called


def test_a_pdf_that_starts_at_its_header_is_left_to_frappes_own_check(scan):
	file = File(pdfs.make_pdf())
	file.check_content()
	assert file.checked_by_frappe and not scan.called
