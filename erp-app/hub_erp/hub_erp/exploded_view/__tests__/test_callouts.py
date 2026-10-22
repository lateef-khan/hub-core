# License: MIT
"""Finding callouts and their leader lines, on the hand-written PDF of `pdfs.py`."""

import pytest

from hub_erp.exploded_view import callouts, pdf_page
from hub_erp.exploded_view.__tests__ import pdfs


@pytest.fixture
def page():
	return pdf_page.read_page(pdfs.make_pdf())


def test_the_small_black_boxes_are_callouts_and_the_larger_one_is_not(page):
	found = callouts.find_outline_callouts(page)
	assert [tuple(round(value) for value in callout.box) for callout in found] == [
		(20, 24, 6, 6),
		(20, 44, 7, 6),
		(20, 64, 8, 6),
		(20, 84, 9, 6),
	]


def test_the_leader_end_is_the_far_end_of_the_thin_line_that_starts_at_the_box(page):
	found = callouts.find_outline_callouts(page)
	width = callouts.attach_leaders(page, found)
	assert width == pytest.approx(0.24)
	assert [callout.anchors for callout in found] == [[[50, 27]], [[50, 37]], [[50, 77]], []]


def test_with_no_thin_lines_the_part_lines_that_start_at_the_callouts_are_the_leaders():
	"""A drawing may draw its leaders as thick as its part lines. Then the width that reaches most callouts is taken,
	and a long edge that only passes a number is not a leader."""
	content = pdfs.CALLOUTS.replace("0.24 w", "0.72 w") + "\n26 73 m 150 73 l S"
	page = pdf_page.read_page(pdfs.make_pdf(content))
	found = callouts.find_outline_callouts(page)
	assert callouts.attach_leaders(page, found) == pytest.approx(0.72)
	assert found[0].anchors == [[50, 27]]


def test_a_range_of_parts_in_the_text_layer_is_one_callout():
	"""The dash and the tilde sit lower than the digits, but they are on the same line of text."""
	content = "BT /F1 6 Tf 20 70 Td (11-3) Tj ET\nBT /F1 6 Tf 20 50 Td (11~3) Tj ET"
	found = callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))
	assert [callout.text for callout in found] == ["11-3", "11-3"]


def test_a_tilde_is_a_dash_and_a_note_beside_a_number_is_left_out():
	assert callouts.number_of("11~3") == "11-3"
	assert callouts.number_of(" 9 5 ") == "95"
	assert callouts.number_of("78(6PCS)") == "78"
	assert callouts.number_of("Bearing seat") == ""
	assert callouts.number_of("15 -(106PCS)") == ""


def test_a_slip_of_one_character_is_put_right_when_one_bom_number_is_meant():
	known = {"79", "77", "11"}
	assert callouts.fit_to_bom("719", known) == "79"  # one character too many
	assert callouts.fit_to_bom("T7", known) == "77"  # a letter for a digit
	assert callouts.fit_to_bom("79", known) == "79"
	assert callouts.fit_to_bom("5", known) == ""
	assert callouts.fit_to_bom("711", {"71", "11"}) == ""  # two numbers fit: do not guess


# A callout (6 tall, like the four of the page) that starts 2 points left of the page; one that is 20 points left of it;
# one that starts below the bottom edge and is mostly outside it; one 3 points past the right edge.
OFF_THE_PAGE = "\n-2 90 8 6 re f\n-20 50 8 6 re f\n100 -4 6 6 re f\n195 30 8 6 re f"


def test_a_box_cut_by_the_page_edge_is_kept_cut_to_the_page_and_one_mostly_outside_is_not():
	page = pdf_page.read_page(pdfs.make_pdf(pdfs.CALLOUTS + OFF_THE_PAGE))
	found = callouts.find_outline_callouts(page)
	assert len(found) == 8
	kept = callouts.on_page(page, found)
	callouts.clip_to_page(page, kept)
	assert [tuple(round(value, 1) for value in callout.box) for callout in kept] == [
		(0, 4, 6, 6),  # 2 points left of the page: 6 of its 8 points are shown
		(20, 24, 6, 6),
		(20, 44, 7, 6),
		(20, 64, 8, 6),
		(195, 64, 5, 6),  # 3 points past the right edge: 5 of its 8 points are shown
		(20, 84, 9, 6),
	]


def test_a_filled_line_with_no_width_is_no_callout():
	"""Some drawings write a line as a filled rectangle 0 wide. It is 6 tall like a digit, but paints nothing and has no box."""
	page = pdf_page.read_page(pdfs.make_pdf(pdfs.CALLOUTS + "\n60 20 0 6 re f"))
	assert len(callouts.find_outline_callouts(page)) == 4
