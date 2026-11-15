# License: MIT
"""The import as a whole, on the hand-written PDF of `pdfs.py`. OCR is a fake that "reads" a number for each box, so
the test does not need tesseract; what it reads is written here."""

import base64
import json

import pytest

from hub_erp.exploded_view import callouts as co
from hub_erp.exploded_view import importer, ocr, pdf_page, raster
from hub_erp.exploded_view.__tests__ import pdfs

# The text the fake reader gives for the box that starts at this height from the top.
READS = {24: "95", 44: "11~3", 64: "719", 84: "42"}


def read_shape(paths, box, dpi=None, padding=None, digits_only=True):
	return READS[round(box[1])] if digits_only else ""


def no_words(image, dpi):
	return []


def word(text, box, dpi, confidence=90.0):
	"""What tesseract gives for a word whose box (x, y, w, h) is in points, on a picture of `dpi`."""
	return ocr.Word(text, confidence, tuple(round(value * dpi / 72) for value in box))


@pytest.fixture
def result():
	return importer.run(
		pdfs.make_pdf(), known={"95", "11-3", "79", "7"}, read_shape=read_shape, read_words=no_words
	)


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


def test_a_range_read_without_its_first_digit_is_the_range_and_not_the_number_without_its_dash():
	"""Machine 550826: OCR reads the outline 11~21 as "1~21". Its BOM has 11-21, and 121 too."""

	def reader(paths, box, dpi=None, padding=None, digits_only=True):
		if round(box[1]) == 44:
			return "1~21" if digits_only else ""
		return read_shape(paths, box, dpi, padding, digits_only)

	known = {"95", "11-21", "121", "79"}
	result = importer.run(pdfs.make_pdf(), known=known, read_shape=reader, read_words=no_words)
	second = result.callouts[1]
	assert (second.text, second.ocr_text, second.fixed) == ("11-21", "1~21", True)


def test_the_page_size_is_taken_from_the_pdf(result):
	assert (result.width, result.height) == (200, 100)


def test_the_svg_is_in_page_points_and_joins_paths_of_one_look():
	"""The three leader lines have the same look, so they are one element with all three in its path data. The line from
	(26, 73) to (50, 73) in the PDF is from (26, 27) to (50, 27) here."""
	svg = importer.run(pdfs.make_pdf(), read_shape=read_shape, read_words=no_words).svg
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


def test_the_report_matches_a_bom_number_with_a_tilde_and_leading_zeros_and_lists_the_boms_own(result):
	report = importer.describe(result, {"95", "11~03", "79", "07"}, "dyaco_no")
	assert "Matched to BOM lines: 3 of 4 callouts (3 of the BOM's 4 numbers)." in report
	assert "Not on the BOM (no line to match): 42 (1)." in report
	assert "On the BOM but with no callout: 07." in report


def test_bom_numbers_with_letters_are_listed_in_order_of_their_leading_digits(result):
	known = {"95", "11-3", "79", "7", "51L", "52", "51", "A1", "M6", "1.5", "9L/R"}
	report = importer.describe(result, known, "dyaco_no")
	assert "On the BOM but with no callout: A1, M6, 1.5, 7, 9L/R, 51, 51L, 52." in report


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

	result = importer.run(pdfs.make_pdf(content), known={"95"}, read_shape=reader, read_words=no_words)
	assert result.skipped == 1 and len(result.callouts) == 4


# A scan: the page is one picture (a grey pixel stretched over it), with nothing drawn.
SCAN = "q 200 0 0 100 0 0 cm BI /W 1 /H 1 /CS /G /BPC 8 /F /AHx ID 80> EI Q"


def test_an_image_only_pdf_is_read_from_its_picture():
	"""OCR finds two numbers on the picture the right way up, at each of the sizes it reads it at. The picture of the
	200 by 100 page is wider than tall the right way up."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word("95", (20, 24, 6, 6), dpi), word("42", (60, 40, 9, 6), dpi, confidence=85.0)]

	result = importer.run(
		pdfs.make_pdf(SCAN), known={"95", "7"}, read_shape=read_shape, read_words=read_words
	)
	assert [(c.text, c.source) for c in result.callouts] == [
		("95", "Page picture and OCR"),
		("42", "Page picture and OCR"),
	]
	assert result.callouts[0].box == pytest.approx((20, 24, 6, 6), abs=0.5)
	assert result.callouts[0].anchors == []
	assert f'href="data:image/png;base64,{base64.b64encode(result.png).decode()}"' in result.svg
	assert not result.svg_is_picture


def test_a_scan_with_a_text_layer_keeps_the_text_and_adds_what_the_picture_has_more():
	"""A scanner's searchable PDF: its text layer has "95". The picture's read of the same place is left out."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word("95", (20, 24, 9, 6), dpi), word("42", (60, 40, 9, 6), dpi)]

	content = SCAN + "\nBT /F1 6 Tf 20 70 Td (95) Tj ET"
	result = importer.run(pdfs.make_pdf(content), known={"95"}, read_words=read_words)
	assert [(c.text, c.source) for c in result.callouts] == [
		("95", "Text layer"),
		("42", "Page picture and OCR"),
	]


def test_a_part_of_a_text_layer_number_that_the_picture_reads_is_left_out():
	"""The text layer has "243". The picture reads "43" inside it: a part of the number, not a callout of its own."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word("43", (24, 26, 7, 4), dpi)]

	content = SCAN + "\nBT /F1 6 Tf 20 70 Td (243) Tj ET"
	result = importer.run(pdfs.make_pdf(content), known={"243", "43"}, read_words=read_words)
	assert [c.text for c in result.callouts] == ["243"]


def test_a_number_off_the_bom_that_ocr_is_not_sure_of_is_left_out_of_the_picture():
	"""A BOM number is taken at a confidence of 30, any other number only at 80: a hatch read as "11" is not a callout."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [
			word("95", (20, 24, 6, 6), dpi, confidence=31.0),
			word("11", (60, 40, 9, 6), dpi, confidence=79.0),
		]

	result = importer.run(pdfs.make_pdf(SCAN), known={"95"}, read_words=read_words)
	assert [c.text for c in result.callouts] == ["95"]


def test_where_the_reads_of_the_page_disagree_the_number_most_of_them_read_is_taken():
	"""The page is read at three sizes: two read "38" at one place, one reads "88" with more confidence."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [
			word("88" if dpi == 300 else "38", (20, 24, 9, 6), dpi, confidence=95.0 if dpi == 300 else 60.0)
		]

	result = importer.run(pdfs.make_pdf(SCAN), known={"38", "88"}, read_words=read_words)
	assert [c.text for c in result.callouts] == ["38"]


def no_line(image, dpi):
	return ""


def test_a_number_most_reads_cut_short_is_taken_whole_where_a_sure_read_has_it_whole():
	"""Machine 598126's 153, drawn with lines: the pictures at 250 and 500 dpi read "153", the others only its "15". At
	another place, two unsure reads of "125" take in a part line's "1" beside a 25 that the others read surely."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		if dpi in (250, 500):
			return [word("153", (20, 24, 9, 6), dpi, 96.0), word("125", (57, 40, 9, 6), dpi, 60.0)]
		return [word("15", (20, 24, 6, 6), dpi, 97.0), word("25", (60, 40, 6, 6), dpi, 95.0)]

	known = {"153", "15", "125", "25"}
	result = importer.run(pdfs.make_pdf(SCAN), known=known, read_words=read_words, read_line=no_line)
	assert [c.text for c in result.callouts] == ["153", "25"]
	assert result.callouts[0].box == pytest.approx((20, 24, 9, 6), abs=0.5)


# A "1" drawn with lines, 1.2 points thick, 2 points left of where OCR reads "63" (44 to 52 points across, 30 to 36 down),
# and a part line going past 2 points left of where it reads "25" (144 to 152 across).
CUT_SHORT = "1.2 w 41.4 64 m 41.4 70 l S 141.4 50 m 141.4 80 l S"


def test_a_number_no_read_has_whole_is_read_again_with_the_ink_beside_it():
	"""Machine 598126's 176, which every read of the page cuts short to "76". The read is widened to the "1" beside it,
	and read again. A part line going past a "25" is not a lost digit."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word("63", (44, 30, 8, 6), dpi, 95.0), word("25", (144, 30, 8, 6), dpi, 95.0)]

	def read_line(image, dpi):
		return "163" if image.width > 12 * dpi / 72 else "125"

	known = {"163", "63", "125", "25"}
	result = importer.run(pdfs.make_pdf(CUT_SHORT), known=known, read_words=read_words, read_line=read_line)
	assert [(c.text, c.ocr_text, c.fixed) for c in result.callouts] == [
		("163", "163", True),
		("25", "25", False),
	]
	assert result.callouts[0].box == pytest.approx((40.8, 30, 11.2, 6), abs=0.5)
	assert result.callouts[1].box == pytest.approx((144, 30, 8, 6), abs=0.5)


def test_a_number_read_twice_a_little_apart_or_in_two_pieces_is_one_callout():
	"""Machine 598126's 29, which some reads place 5 points to the right of the others; and machine 525018's 124, which
	reads find as "124", as its "12", and as its "24" too far right of the "12" to be in the same place."""

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		pieces = {
			200: ("12", (60, 40, 6, 6), 97.0),
			300: ("12", (60, 40, 6, 6), 97.0),
			400: ("24", (64, 40, 5, 6), 95.0),
		}
		number, box, confidence = pieces.get(dpi, ("124", (60, 40, 9, 6), 90.0))
		x = 20 if dpi in (200, 300) else 25
		return [word("29", (x, 24, 8, 6), dpi), word(number, box, dpi, confidence)]

	known = {"29", "12", "24", "124"}
	result = importer.run(pdfs.make_pdf(SCAN), known=known, read_words=read_words, read_line=no_line)
	assert [c.text for c in result.callouts] == ["29", "124"]


# Three numbers drawn with lines at 60 points across, each with a thin leader from its right side; a "4" OCR reads in a
# bolt head at 150 across has no leader.
LEADERED = "0.24 w 69 67 m 90 67 l S 69 47 m 90 47 l S 69 27 m 90 27 l S 0.72 w 120 10 m 190 10 l S"


def test_a_lone_digit_no_leader_starts_at_is_no_callout_where_the_leaders_were_found():
	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word(n, (60, y, 9, 6), dpi) for n, y in (("51", 30), ("52", 50), ("53", 70))] + [
			word("4", (150, 40, 3, 6), dpi, 95.0)
		]

	known = {"51", "52", "53", "4"}
	result = importer.run(pdfs.make_pdf(LEADERED), known=known, read_words=read_words, read_line=no_line)
	assert [c.text for c in result.callouts] == ["51", "52", "53"]
	assert all(c.anchors for c in result.callouts)


def test_an_image_only_pdf_is_refused_where_there_is_no_ocr(monkeypatch):
	monkeypatch.setattr(importer.ocr, "available", lambda: False)
	with pytest.raises(pdf_page.PdfError, match="Not supported here: image-only PDF"):
		importer.run(pdfs.make_pdf(SCAN))


def test_an_empty_page_is_refused():
	with pytest.raises(pdf_page.PdfError, match="Not supported: the page is empty"):
		importer.run(pdfs.make_pdf("BT /F1 6 Tf 20 70 Td (95) Tj ET"), read_words=no_words)


def test_a_callout_ocr_could_not_read_takes_the_bom_number_the_page_picture_has_there():
	"""The outline at 84 points down reads as nothing. The page picture reads "7" in the same place."""

	def unread_at_84(paths, box, dpi=None, padding=None, digits_only=True):
		return "" if round(box[1]) == 84 else read_shape(paths, box, dpi, padding, digits_only)

	def read_words(image, dpi):
		return [word("7", (20, 84, 9, 6), dpi)] if image.width > image.height else []

	result = importer.run(
		pdfs.make_pdf(), known={"95", "11-3", "79", "7"}, read_shape=unread_at_84, read_words=read_words
	)
	last = result.callouts[-1]
	assert (last.text, last.ocr_text, last.fixed) == ("7", "", True)
	assert [c.text for c in result.callouts] == ["95", "11-3", "79", "7"]


def test_an_outline_read_as_digits_takes_the_bom_number_with_a_letter_that_it_reads_without_the_digit_limit():
	"""The shape at 24 points down is "51L": read with digits only it is "511", and read again without the limit it is
	what it is."""

	def reader(paths, box, dpi=None, padding=None, digits_only=True):
		if round(box[1]) == 24:
			return "511" if digits_only else "51L"
		return read_shape(paths, box, dpi, padding, digits_only)

	result = importer.run(
		pdfs.make_pdf(), known={"51L", "11-3", "79"}, read_shape=reader, read_words=no_words
	)
	first = result.callouts[0]
	assert (first.text, first.ocr_text) == ("51L", "511")


# Machine 598126 in small: a page whose numbers are drawn with lines, as a CAD program's line font draws them, as thick as
# the part lines (0.72 points). The "1" of "128" is the upright line at x = 40, 30 to 36 points from the top.
LINE_FONT = "0.72 w 40 64 m 40 70 l S 100 50 m 180 50 l S"


def stroke_points(image, dpi):
	"""How thick the "1" of `LINE_FONT` is on a picture of `dpi`, in points: the dark pixels across it, at mid height."""
	scale = dpi / 72
	row = round(33 * scale)
	return sum(image.getpixel((x, row)) < 128 for x in range(round(36 * scale), round(44 * scale))) / scale


def read_line_font(image, dpi):
	"""OCR of `LINE_FONT` as tesseract reads 598126: "51L" and "51R" on every picture the right way up, "128" only where
	its lines are thinner than the part lines, and at 300 dpi an unsure "4" in a bolt head."""
	if image.width < image.height:
		return []
	words = [word("51L", (60, 30, 12, 6), dpi), word("51R", (60, 60, 12, 6), dpi)]
	if stroke_points(image, dpi) < 0.5:
		words.append(word("128", (38, 30, 12, 6), dpi))
	if dpi == 300:
		words.append(word("4", (150, 70, 3, 6), dpi, confidence=50.0))
	return words


def test_numbers_drawn_with_lines_and_numbers_with_a_bom_letter_become_callouts():
	result = importer.run(
		pdfs.make_pdf(LINE_FONT), known={"128", "51L", "51R", "4"}, read_words=read_line_font
	)
	assert [(c.text, c.source) for c in result.callouts] == [
		("128", "Page picture and OCR"),
		("51L", "Page picture and OCR"),
		("51R", "Page picture and OCR"),
	]
	report = importer.describe(result, {"128", "51L", "51R", "4", "51"})
	assert "Matched to BOM lines: 3 of 3 callouts (3 of the BOM's 5 numbers)." in report
	assert "On the BOM but with no callout: 4, 51." in report


def test_the_page_read_again_with_thinner_lines_has_them_thinner_by_a_third_of_a_point():
	"""The "1" of `LINE_FONT` is 0.72 points thick. Made 0.3 points thinner on each side it is about 0.12 points thick, at
	most one pixel at any size."""
	for dpi in (250, 500):
		picture = raster.page_picture(pdfs.make_pdf(LINE_FONT), dpi)
		assert stroke_points(picture, dpi) == pytest.approx(0.72, abs=72 / dpi)
		assert stroke_points(ocr.thinned(picture, dpi), dpi) <= 72 / dpi


# A portrait page, 100 by 200 points, with its drawing on its side. Five callouts read from bottom to top, each 6 points
# wide and 12 tall on the page, at (60, y) for y of 30, 60, 90, 120 and 150 points from the top. Each has a thin leader
# from the middle of its right side to x = 90. A grey square marks the page's top left corner (grey is not a callout).
SIDEWAYS_Y = (30, 60, 90, 120, 150)
SIDEWAYS = "\n".join(
	["0.5 g 0 190 10 10 re f 0 g", "0.24 w"]
	+ [f"66 {200 - y - 6} m 90 {200 - y - 6} l S" for y in SIDEWAYS_Y]
)


def read_sideways(image, dpi):
	"""OCR of the sideways page: it reads the five numbers only on the picture turned a quarter clockwise. Turned so, the
	page is 200 by 100 points, the grey corner is at its top right, and a point (x, y) of the page is at (200 - y, x)."""
	scale = dpi / 72
	if image.width < image.height or image.getpixel((round(195 * scale), round(5 * scale))) > 200:
		return []
	return [word(str(number), (188 - y, 60, 12, 6), dpi) for number, y in enumerate(SIDEWAYS_Y, start=1)]


def test_a_drawing_drawn_sideways_is_read_turned_and_its_hotspots_are_put_back_on_the_page():
	result = importer.run(
		pdfs.make_pdf(SIDEWAYS, width=100, height=200),
		known={"1", "2", "3", "4", "5"},
		read_words=read_sideways,
	)
	assert result.turn == 90
	assert (result.width, result.height) == (100, 200)
	by_text = {c.text: c for c in result.callouts}
	assert sorted(by_text) == ["1", "2", "3", "4", "5"]
	for number, y in enumerate(SIDEWAYS_Y, start=1):
		assert by_text[str(number)].box == pytest.approx((60, y, 6, 12), abs=0.5)
		assert by_text[str(number)].anchors == [[90, y + 6]]
	assert "The drawing is drawn sideways on the page" in " ".join(importer.describe(result, set()))


def test_a_turn_a_person_chose_is_used_and_the_vote_on_the_way_up_is_skipped():
	"""The sideways page of the test above, read with no turn chosen, is voted at 90. A person who chose 0 gets it read as it
	lies: the fake reader sees a portrait picture and reads nothing."""
	sideways = pdfs.make_pdf(SIDEWAYS, width=100, height=200)
	known = {"1", "2", "3", "4", "5"}
	chosen = importer.run(sideways, known=known, read_words=read_sideways, chosen_turn=90)
	assert chosen.turn == 90
	assert sorted(c.text for c in chosen.callouts) == ["1", "2", "3", "4", "5"]
	as_it_lies = importer.run(sideways, known=known, read_words=read_sideways, chosen_turn=0)
	assert as_it_lies.turn == 0
	assert as_it_lies.callouts == []


def test_a_page_read_upside_down_by_choice_has_its_hotspots_on_the_page_as_it_is():
	"""The same hand-written page read at each turn: its callouts are where the PDF has them, whichever way it is read."""
	upright = importer.run(pdfs.make_pdf(), read_words=no_words)
	upside_down = importer.run(pdfs.make_pdf(), read_words=no_words, chosen_turn=180)
	assert upside_down.turn == 180
	assert (upside_down.width, upside_down.height) == (200, 100)
	assert len(upside_down.callouts) == len(upright.callouts) == 4

	# The callouts are in reading order of the page as it was read, so the order is the other way round.
	def by_place(callouts):
		return sorted(callouts, key=lambda callout: callout.box[1])

	for turned, as_it_is in zip(by_place(upside_down.callouts), by_place(upright.callouts), strict=True):
		assert turned.box == pytest.approx(as_it_is.box, abs=0.5)
		assert [v for point in turned.anchors for v in point] == pytest.approx(
			[v for point in as_it_is.anchors for v in point], abs=0.5
		)
	assert "upside down" in " ".join(importer.describe(upside_down, set()))


def test_digits_set_far_apart_that_the_page_picture_reads_as_one_bom_number_are_one_callout():
	""" "1" is a shape 3 wide and "2" one 4 wide, both 6 tall, 2 points apart: too far apart to be joined as one number by
	their outlines alone. The page picture reads "12" over both. A second pair is 5 points apart: that is a space, not
	one number."""
	content = "20 70 3 6 re f\n25 70 4 6 re f\n20 30 3 6 re f\n28 30 4 6 re f"

	def read_digit(paths, box, dpi=None, padding=None, digits_only=True):
		return {20: "1", 25: "2", 28: "2"}[round(box[0])]

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word("12", (20, 24, 9, 6), dpi), word("12", (20, 64, 12, 6), dpi)]

	result = importer.run(pdfs.make_pdf(content), known={"12"}, read_shape=read_digit, read_words=read_words)
	assert [(c.text, c.ocr_text, c.fixed, tuple(round(v) for v in c.box)) for c in result.callouts] == [
		("12", "12", True, (20, 24, 9, 6)),
		("1", "1", False, (20, 64, 3, 6)),
		("2", "2", False, (28, 64, 4, 6)),
	]


def test_small_black_shapes_where_the_page_picture_reads_no_number_are_not_callouts():
	"""The page picture reads ten BOM numbers, none of them where the four black boxes are: the boxes are bolt heads on a
	drawing whose numbers are drawn with lines, and the numbers are the callouts. Under the tenth number, "10", are two
	shapes 2 points apart that read "1" and "0": they are its digits, and they stay, joined."""
	places = [(110 + 15 * (index % 5), 20 + 20 * (index // 5)) for index in range(10)]
	content = pdfs.CALLOUTS + "\n170 54 3 6 re f\n175 54 4 6 re f"

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word(str(number), (x, y, 9, 6), dpi) for number, (x, y) in enumerate(places, start=1)]

	def read_digit(paths, box, dpi=None, padding=None, digits_only=True):
		return {170: "1", 175: "0"}[round(box[0])]

	known = {str(number) for number in range(1, 11)}
	result = importer.run(pdfs.make_pdf(content), known=known, read_shape=read_digit, read_words=read_words)
	assert result.not_callouts == 4
	assert sorted(c.text for c in result.callouts) == sorted(known)
	ten = next(c for c in result.callouts if c.text == "10")
	assert (ten.source, ten.ocr_text, tuple(round(v) for v in ten.box)) == (
		"Outlines and OCR",
		"10",
		(170, 40, 9, 6),
	)
	assert {c.source for c in result.callouts if c.text != "10"} == {"Page picture and OCR"}
	assert "4 small black shapes (or groups of them) were not taken as callouts" in " ".join(
		importer.describe(result, known)
	)


def _reads_one(paths, box, dpi=None, padding=None, digits_only=True):
	return "1"


def test_every_row_has_a_box_on_the_page_and_a_width():
	"""One callout 2 points left of the page, one 20 left of it, one mostly below it, and a hairline 0 wide and 6 tall: the
	rows hold the four callouts of the page and the one that is cut by its edge, cut to the page. A row with a negative
	number, or none, is refused when it is saved."""
	content = pdfs.CALLOUTS + "\n-2 90 8 6 re f\n-20 50 8 6 re f\n100 -4 6 6 re f\n60 20 0 6 re f"
	result = importer.run(pdfs.make_pdf(content), read_shape=_reads_one, read_words=no_words)
	boxes = [(row["x"], row["y"], row["w"], row["h"]) for row in importer.to_rows(result)]
	assert boxes == [(0, 4, 6, 6), (20, 24, 6, 6), (20, 44, 7, 6), (20, 64, 8, 6), (20, 84, 9, 6)]


def test_a_drawing_with_too_many_lines_for_a_file_is_the_picture_of_its_page():
	"""A limit of 100 bytes is less than the page's lines make. The SVG is then the page's picture at the page's size, with
	the callouts found as before."""
	result = importer.run(pdfs.make_pdf(), read_shape=read_shape, read_words=no_words, max_svg_bytes=100)
	assert result.svg_is_picture
	assert result.svg.startswith(
		'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100">'
	)
	assert f'href="data:image/png;base64,{base64.b64encode(result.png).decode()}"' in result.svg
	assert len(result.callouts) == 4
	assert any("picture of the page" in line for line in importer.describe(result, set()))


def test_a_drawing_that_fits_the_limit_keeps_its_lines(result):
	assert not result.svg_is_picture and "<image" not in result.svg


def test_the_page_picture_reading_the_text_layer_numbers_does_not_drop_the_outline_callouts():
	"""The text layer has ten BOM numbers, and the page picture reads them in the same places. The picture reads nothing
	where the four black boxes are, but the text layer's numbers are no evidence against them: the boxes stay callouts."""
	text = "\n".join(
		f"BT /F1 6 Tf {110 + 15 * (index % 5)} {85 - 15 * (index // 5)} Td ({index + 1}) Tj ET"
		for index in range(10)
	)
	pdf = pdfs.make_pdf(pdfs.CALLOUTS + "\n" + text)
	layer = co.find_text_callouts(pdf_page.read_page(pdf))
	assert len(layer) == 10

	def read_words(image, dpi):
		if image.width < image.height:
			return []
		return [word(callout.text, callout.box, dpi) for callout in layer]

	known = {str(number) for number in range(1, 11)} | {"95", "11-3", "79", "42"}
	result = importer.run(pdf, known=known, read_shape=read_shape, read_words=read_words)
	assert result.not_callouts == 0
	assert sorted(c.text for c in result.callouts) == sorted(known)


def test_the_report_of_a_scan_of_two_pages_with_no_callout_says_what_a_person_must_do():
	result = importer.Result(
		width=200,
		height=100,
		svg="",
		png=b"",
		png_size=(0, 0),
		page_count=2,
		text_objects=1,
		annotations=1,
		images=1,
	)
	assert importer.describe(result, set()) == [
		"Page: 200.00 by 100.00 points. Drawing paths: 0.",
		"The PDF has 2 pages. Only page 1 was read.",
		(
			"The page is a picture (an image-only PDF, such as a scan). OCR found the callouts on it: check the boxes "
			"as well as the numbers. The SVG holds the picture."
		),
		"Callouts found: 0.",
		"No callout was found. Place the boxes by hand.",
		"No BOM numbers to match: nothing was matched to a BOM line.",
		"Left out of the SVG: 1 text objects, 0 pictures and 1 annotations (a stamp, for example).",
	]


def test_the_report_names_the_quarter_turn_a_drawing_was_read_at():
	result = importer.Result(width=200, height=100, svg="", png=b"", png_size=(0, 0), path_count=5, turn=270)
	assert (
		"The drawing is drawn sideways on the page: it was read turned a quarter anticlockwise. "
		"The hotspots are on the page as it is, and the viewer shows the page turned upright."
	) in importer.describe(result, set())
