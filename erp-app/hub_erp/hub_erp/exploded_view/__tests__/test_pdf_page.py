# License: MIT
"""The page reader, on the hand-written PDF of `pdfs.py`: its numbers are the ones written in that file."""

import pytest

from hub_erp.exploded_view import pdf_page
from hub_erp.exploded_view.__tests__ import pdfs


def test_the_page_size_is_the_media_box():
	page = pdf_page.read_page(pdfs.make_pdf())
	assert (page.width, page.height) == (200, 100)


def test_a_box_is_in_points_from_the_top_left():
	"""The glyph is drawn from (20, 70) to (26, 76) with the PDF's origin at the bottom left of a 100 point page."""
	box = pdf_page.read_page(pdfs.make_pdf()).paths[0].box
	assert box == pytest.approx((20, 24, 26, 30))


def test_a_rotated_page_is_read_as_it_is_shown():
	"""Turned 90 degrees clockwise the page is 100 wide and 200 tall, and a point (x, y) is shown at (y, x)."""
	page = pdf_page.read_page(pdfs.make_pdf(rotate=90))
	assert (page.width, page.height) == (100, 200)
	assert page.paths[0].box == pytest.approx((70, 20, 76, 26))


def test_a_line_keeps_its_width_and_a_filled_shape_has_no_outline():
	filled, line = pdf_page.read_page(pdfs.make_pdf()).paths[0], pdf_page.read_page(pdfs.make_pdf()).paths[5]
	assert filled.is_glyph_like and not line.is_glyph_like
	assert line.width == pytest.approx(0.24)


def test_a_file_that_is_not_a_pdf_is_refused_with_a_message():
	with pytest.raises(pdf_page.PdfError, match="not a readable PDF"):
		pdf_page.read_page(b"this is not a pdf")
