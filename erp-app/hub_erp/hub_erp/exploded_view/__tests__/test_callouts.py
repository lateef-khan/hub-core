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


def test_a_number_ends_in_a_letter_only_where_the_bom_writes_numbers_so():
	"""Machine 598126's BOM has 9L, 9R, 33L, 33R, 51L and 51R: the part's left and right. Its "X" lines have no callout."""
	letters = callouts.suffixes({"51L", "51R", "9L", "33R", "95", "19-1", "X"})
	assert letters == "LR"
	assert callouts.number_of("51L", letters) == "51L"
	assert callouts.number_of("51R(2PCS)", letters) == "51R"
	assert callouts.number_of("4X", letters) == ""
	assert callouts.number_of("51L") == ""


def test_a_number_with_a_bom_letter_in_the_text_layer_is_one_callout():
	content = "BT /F1 6 Tf 20 70 Td (51L) Tj ET\nBT /F1 6 Tf 20 50 Td (4X) Tj ET"
	found = callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)), "LR")
	assert [callout.text for callout in found] == ["51L"]


def test_a_slip_of_one_character_is_put_right_when_one_bom_number_is_meant():
	known = {"79", "77", "11"}
	assert callouts.fit_to_bom("719", known) == "79"  # one character too many
	assert callouts.fit_to_bom("T7", known) == "77"  # a letter for a digit
	assert callouts.fit_to_bom("79", known) == "79"
	assert callouts.fit_to_bom("5", known) == ""
	assert callouts.fit_to_bom("711", {"71", "11"}) == ""  # two numbers fit: do not guess


def test_a_range_that_lost_its_first_digits_is_put_right_and_its_dash_is_never_taken_out():
	"""OCR's reads of machine 550826's outlines 11~21, 11~22, 11~7, 12~3 and 11~9. Its BOM has the ranges and also 121,
	122, 17, 23 and 9, which the reads are without their dash."""
	known = {"11-21", "121", "11-22", "122", "11-7", "17", "12-3", "23", "11-9", "12-9", "9"}
	assert callouts.fit_to_bom("1~21", known) == "11-21"
	assert callouts.fit_to_bom("1~22", known) == "11-22"
	assert callouts.fit_to_bom("1~7", known) == "11-7"
	assert callouts.fit_to_bom("2~3", known) == "12-3"
	assert callouts.fit_to_bom("~9", known) == ""  # 11-9 or 12-9: do not guess, and never 9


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


def test_a_number_written_down_the_page_reads_whole_with_no_turn():
	"""A drawing drawn sideways writes each number down the page: the text matrix is turned 90 degrees. `133` and `68`
	stand side by side, so a digit of one shares a row with a digit of the other."""
	content = "BT /F1 8 Tf 0 1 -1 0 40 20 Tm (133) Tj ET\nBT /F1 8 Tf 0 1 -1 0 52 20 Tm (68) Tj ET"
	assert sorted(
		c.text for c in callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))
	) == ["133", "68"]


def test_a_font_with_boxes_much_taller_than_its_letters_does_not_split_a_number():
	"""In `/F2` a digit's font box is 6 times as tall as its ink, so the next digit starts inside it."""
	content = "BT /F2 6 Tf 20 40 Td (216) Tj ET\nBT /F2 6 Tf 20 20 Td (18) Tj ET"
	found = callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))
	assert sorted(c.text for c in found) == ["18", "216"]
	assert all(c.box[3] < 12 for c in found)  # as tall as the digits, not as their font box


def test_a_tightly_set_number_is_one_callout():
	"""A negative character spacing sets the digits so close that their font boxes overlap."""
	content = "BT /F1 7 Tf -1.5 Tc 20 40 Td (18) Tj ET"
	assert [c.text for c in callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))] == ["18"]


def test_a_number_drawn_twice_in_the_same_place_is_one_callout():
	"""A drawing program makes bold by drawing the text twice, the second time a little larger."""
	content = "BT /F1 7 Tf 20 40 Td (216) Tj ET\nBT /F1 7.5 Tf 20 40 Td (216) Tj ET"
	assert [c.text for c in callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))] == [
		"216"
	]


def test_digits_written_one_to_a_string_are_joined_along_the_page():
	content = "\n".join(f"BT /F1 7 Tf {20 + 4 * i} 40 Td ({d}) Tj ET" for i, d in enumerate("216"))
	assert [c.text for c in callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))] == [
		"216"
	]


def test_digits_written_one_to_a_string_and_drawn_twice_are_one_callout():
	"""Each digit is a string of its own, and the number is drawn a second time a little larger for bold, after another
	number: the copy of each digit stands beside the other digit too."""
	content = (
		"BT /F1 7 Tf 20 40 Td (1) Tj ET\nBT /F1 7 Tf 25.2 40 Td (6) Tj ET\nBT /F1 7 Tf 100 100 Td (99) Tj ET\n"
		"BT /F1 7.5 Tf 20 40 Td (1) Tj ET\nBT /F1 7.5 Tf 25.4 40 Td (6) Tj ET"
	)
	found = callouts.find_text_callouts(pdf_page.read_page(pdfs.make_pdf(content)))
	assert sorted(c.text for c in found) == ["16", "99"]


def test_a_line_too_short_to_be_a_leader_is_not_one():
	"""A thin tick 2.5 points long starts beside the fourth box and ends past its margin: too short for a leader."""
	page = pdf_page.read_page(pdfs.make_pdf(pdfs.CALLOUTS + "\n0.24 w\n32.5 13 m 35 13 l S"))
	found = callouts.find_outline_callouts(page)
	callouts.attach_leaders(page, found)
	assert found[3].anchors == []
