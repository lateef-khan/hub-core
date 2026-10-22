# License: MIT
"""The import as a whole, on the hand-written PDF of `pdfs.py`. OCR is a fake that "reads" a number for each box, so
the test does not need tesseract; what it reads is written here."""

import base64
import json

import pytest

from hub_erp.exploded_view import importer, pdf_page
from hub_erp.exploded_view.__tests__ import pdfs

# The text the fake reader gives for the box that starts at this height from the top.
READS = {24: "95", 44: "11~3", 64: "719", 84: "42"}


def read_shape(paths, box, dpi=None, padding=None, digits_only=True):
	return READS[round(box[1])] if digits_only else ""


@pytest.fixture
def result():
	return importer.run(pdfs.make_pdf(), known={"95", "11-3", "79", "7"}, read_shape=read_shape)


def test_each_callout_has_its_number_its_box_and_its_leader_end(result):
	assert [(c.text, tuple(round(v) for v in c.box), c.anchors) for c in result.callouts] == [
		("95", (20, 24, 6, 6), [[50, 27]]),
		("11-3", (20, 44, 7, 6), [[50, 37]]),
		("79", (20, 64, 8, 6), [[50, 77]]),
		("42", (20, 84, 9, 6), []),
	]


def test_a_number_the_bom_does_not_have_is_kept_and_a_slip_is_put_right(result):
	by_text = {c.text: c for c in result.callouts}
	assert by_text["79"].ocr_text == "719" and by_text["79"].fixed
	assert by_text["42"].ocr_text == "42" and not by_text["42"].fixed


def test_the_page_size_is_taken_from_the_pdf(result):
	assert (result.width, result.height) == (200, 100)


def test_the_svg_is_in_page_points_and_joins_paths_of_one_look():
	"""The three leader lines have the same look, so they are one element with all three in its path data. The line from
	(26, 73) to (50, 73) in the PDF is from (26, 27) to (50, 27) here."""
	svg = importer.run(pdfs.make_pdf(), read_shape=read_shape).svg
	assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"')
	assert 'd="M26 27L50 27M27 47L50 37M28 67L50 77"' in svg


def test_the_motion_png_is_a_png_as_large_as_the_page_allows(result):
	assert result.png.startswith(b"\x89PNG")
	assert result.png_size == (800, 400)


def test_rows_are_unchecked_suggestions_with_the_ocr_read_beside_them(result):
	row = importer.to_rows(result)[2]
	assert row["callout_number"] == "79" and row["ocr_text"] == "719" and row["checked"] == 0
	assert row["source"] == "Outlines and OCR, fixed to a BOM number"
	assert (row["x"], row["y"], row["w"], row["h"]) == (20, 64, 8, 6)
	assert json.loads(row["anchors"]) == [[50, 77]]


def test_the_report_names_the_numbers_with_no_bom_line_and_the_bom_numbers_with_no_callout(result):
	report = importer.describe(result, {"95", "11-3", "79", "7"}, "dyaco_no")
	assert "Callouts found: 4 (4 from outlines and ocr)." in report
	assert "Leader lines: found for 3 of 4 callouts (stroke width 0.24)." in report
	assert "Matched to BOM lines: 3 of 4 callouts (3 of the BOM's 4 numbers)." in report
	assert "Not on the BOM (no line to match): 42 (1)." in report
	assert "On the BOM but with no callout: 7." in report


def test_a_second_import_keeps_a_checked_callout_and_replaces_the_others(result):
	checked = [{"x": 20, "y": 24, "w": 6, "h": 6}]
	fresh = importer.rows_beside(checked, importer.to_rows(result))
	assert [row["callout_number"] for row in fresh] == ["11-3", "79", "42"]


def test_without_ocr_every_box_is_placed_and_the_number_is_left_for_a_person(monkeypatch):
	monkeypatch.setattr(importer.ocr, "available", lambda: False)
	result = importer.run(pdfs.make_pdf())
	assert [c.text for c in result.callouts] == ["?", "?", "?", "?"]
	assert (
		"OCR is not installed in this image: 4 callouts have no number (?). Type them."
		in importer.describe(result, set())
	)


def test_a_wide_shape_read_as_words_is_a_note_and_is_left_out():
	"""The 12 point box is 12 wide: a word-like read of a box that wide is text on the drawing, not a callout."""
	content = pdfs.CALLOUTS + "\n40 10 40 6 re f"

	def reader(paths, box, dpi=None, padding=None, digits_only=True):
		return (
			("" if digits_only else "Bearing seat")
			if box[2] > 30
			else read_shape(paths, box, digits_only=digits_only)
		)

	result = importer.run(pdfs.make_pdf(content), known={"95"}, read_shape=reader)
	assert result.skipped == 1 and len(result.callouts) == 4


def test_an_image_only_pdf_is_refused_as_not_supported():
	"""A page that is one picture (a scan) has no drawn lines and no text: there is nothing to read callouts from."""
	picture = "q 200 0 0 100 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 /F /AHx ID 80> EI Q"
	with pytest.raises(pdf_page.PdfError, match="Not supported: image-only PDF"):
		importer.run(pdfs.make_pdf(picture), read_shape=read_shape)


def test_a_scan_with_a_text_layer_is_refused_too():
	"""A scanner's searchable PDF: the picture, with its OCR text written over it. The SVG would be a blank page."""
	content = (
		"q 200 0 0 100 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 /F /AHx ID 80> EI Q\nBT /F1 6 Tf 20 70 Td (95) Tj ET"
	)
	with pytest.raises(pdf_page.PdfError, match="Not supported: image-only PDF"):
		importer.run(pdfs.make_pdf(content), read_shape=read_shape)


def _reads_one(paths, box, dpi=None, padding=None, digits_only=True):
	return "1"


def test_every_row_has_a_box_on_the_page_and_a_width():
	"""One callout 2 points left of the page, one 20 left of it, one mostly below it, and a hairline 0 wide and 6 tall: the
	rows hold the four callouts of the page and the one that is cut by its edge, cut to the page. A row with a negative
	number, or none, is refused when it is saved."""
	content = pdfs.CALLOUTS + "\n-2 90 8 6 re f\n-20 50 8 6 re f\n100 -4 6 6 re f\n60 20 0 6 re f"
	result = importer.run(pdfs.make_pdf(content), read_shape=_reads_one)
	boxes = [(row["x"], row["y"], row["w"], row["h"]) for row in importer.to_rows(result)]
	assert boxes == [(0, 4, 6, 6), (20, 24, 6, 6), (20, 44, 7, 6), (20, 64, 8, 6), (20, 84, 9, 6)]


def test_a_drawing_with_too_many_lines_for_a_file_is_the_picture_of_its_page():
	"""A limit of 100 bytes is less than the page's lines make. The SVG is then the page's picture at the page's size, with
	the callouts found as before."""
	result = importer.run(pdfs.make_pdf(), read_shape=read_shape, max_svg_bytes=100)
	assert result.svg_is_picture
	assert result.svg.startswith(
		'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100">'
	)
	assert f'href="data:image/png;base64,{base64.b64encode(result.png).decode()}"' in result.svg
	assert len(result.callouts) == 4
	assert any("picture of the page" in line for line in importer.describe(result, set()))


def test_a_drawing_that_fits_the_limit_keeps_its_lines(result):
	assert not result.svg_is_picture and "<image" not in result.svg
