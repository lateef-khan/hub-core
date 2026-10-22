# License: MIT
"""Reading tesseract's TSV output: the rows here are as tesseract 5 writes them."""

import subprocess

from PIL import Image

from hub_erp.exploded_view import ocr

TSV = "\n".join(
	"\t".join(row)
	for row in (
		(
			"level",
			"page_num",
			"block_num",
			"par_num",
			"line_num",
			"word_num",
			"left",
			"top",
			"width",
			"height",
			"conf",
			"text",
		),
		("1", "1", "0", "0", "0", "0", "0", "0", "2480", "3508", "-1", ""),
		("4", "1", "3", "1", "1", "0", "812", "406", "51", "29", "-1", ""),
		("5", "1", "3", "1", "1", "1", "812", "406", "51", "29", "96.410141", "52-1"),
		("5", "1", "4", "1", "1", "1", "1404", "980", "33", "29", "41.5", " 7 "),
		("5", "1", "5", "1", "1", "1", "100", "100", "20", "20", "95.0", " "),
	)
)


def test_each_word_row_is_a_word_with_its_box_in_pixels_and_its_confidence():
	assert ocr.parse_tsv(TSV) == [
		ocr.Word("52-1", 96.410141, (812, 406, 51, 29)),
		ocr.Word("7", 41.5, (1404, 980, 33, 29)),
	]


def test_no_output_is_no_words():
	assert ocr.parse_tsv("") == []


def test_a_page_read_that_runs_out_of_time_or_fails_is_no_words(monkeypatch):
	image = Image.new("L", (10, 10), 255)

	def too_slow(command, **options):
		raise subprocess.TimeoutExpired(command, options["timeout"])

	monkeypatch.setattr(ocr.subprocess, "run", too_slow)
	assert ocr.read_words(image) == []

	def fails(command, **options):
		return subprocess.CompletedProcess(command, 1, stdout=TSV.encode(), stderr=b"Error")

	monkeypatch.setattr(ocr.subprocess, "run", fails)
	assert ocr.read_words(image) == []
