# License: MIT
"""Which way up a drawing is read, and the way back to the page, with numbers worked out by hand."""

import pytest

from hub_erp.exploded_view import orientation, pdf_page
from hub_erp.exploded_view.__tests__ import pdfs


def test_a_drawing_drawn_sideways_is_read_at_the_turn_that_names_the_most_bom_numbers():
	"""The A4 drawing 100007: OCR of the page names 3 BOM numbers as it is, 74 turned a quarter clockwise, 14 the other way."""
	assert orientation.choose({0: 3, 90: 74, 270: 14}) == 90
	assert orientation.choose({0: 1, 90: 6, 270: 48}) == 270


def test_a_drawing_the_right_way_up_is_not_turned_by_a_few_reads_of_digits_on_their_side():
	assert orientation.choose({0: 94, 90: 5, 270: 3}) == 0
	assert orientation.choose({0: 0, 90: 4, 270: 0}) == 0  # fewer than 5 more
	assert orientation.choose({0: 20, 90: 29, 270: 0}) == 0  # not 1.5 times as many
	assert orientation.choose({}) == 0


def test_a_box_found_on_the_turned_page_is_put_back_on_the_page():
	"""A page 100 wide and 200 tall, turned a quarter clockwise, is 200 wide and 100 tall. Its top left corner (0, 0) is
	the turned page's top right (200, 0), so the box at (150, 10), 20 by 6, is at (10, 30), 6 by 20, on the page."""
	assert orientation.box_back(90, 100, 200, (150, 10, 20, 6)) == pytest.approx((10, 30, 6, 20))
	# Turned anticlockwise (270) the page's top left is the turned page's bottom left (0, 100).
	assert orientation.box_back(270, 100, 200, (150, 10, 20, 6)) == pytest.approx((84, 150, 6, 20))
	assert orientation.back(270, 100, 200)(0, 100) == (0, 0)
	assert orientation.box_back(0, 100, 200, (150, 10, 20, 6)) == (150, 10, 20, 6)


def test_the_page_is_read_turned():
	"""The glyph from (20, 24) to (26, 30) of the 200 by 100 page, turned a quarter clockwise: the page is 100 by 200 and
	a point (x, y) is at (100 - y, x)."""
	page = pdf_page.read_page(pdfs.make_pdf(), turn=90)
	assert (page.width, page.height) == (100, 200)
	assert page.paths[0].box == pytest.approx((70, 20, 76, 26))
	assert pdf_page.read_page(pdfs.make_pdf(), turn=270).paths[0].box == pytest.approx((24, 174, 30, 180))
