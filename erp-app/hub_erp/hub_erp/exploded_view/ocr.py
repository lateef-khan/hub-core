# License: MIT
"""Reading the number inside a callout whose digits are outlines, not text.

A drawing program often turns every digit into a filled shape, so the PDF has no text to read. The shapes of one
callout are drawn alone, black on white and large, and tesseract (Apache-2.0) reads the picture. Drawing only the
callout's own shapes keeps the part lines that touch the number out of the picture: reading the whole drawing at once
found about 270 of 342 callouts, with junk. The result is a suggestion for a person to check, never a fact.

A drawing whose numbers are not shapes of their own (they are drawn with lines, as a CAD program's line font
draws them, or the page is one scanned picture) is read the other way: the whole page is drawn as a picture and
tesseract finds the numbers on it (`read_words`), each with its box. That read also tells which way up the drawing is
(`orientation`).

tesseract is a program in the image, not a Python package. Without it the import still places every box, and
the numbers are left for a person to type (`available`).
"""

import io
import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

# Pixels for each inch of the picture: 360 dpi, so a six point number is about 30 pixels tall, the height tesseract
# reads best. At 600 dpi it read "79" as "719" and "74" as "714".
DPI = 360
PADDING = 4.0
# Other sizes for a second look at a read that is not on the BOM. Tesseract's slips differ with the size and the
# border, so a number it misreads at one size is often right at another.
SECOND_LOOKS = ((240, 8.0), (240, 2.0), (300, 6.0))
CURVE_STEPS = 8
TIMEOUT_SECONDS = 20
# One line (page segmentation mode 7). One word (mode 8) dropped the first digit of "91" and "11". With the whitelist
# only the digits and the "~" and "-" of a range of parts are allowed.
LINE = "7"
DIGITS = ("-c", "tessedit_char_whitelist=0123456789~-")
# The whole page: 300 dpi, and sparse text (mode 11), which finds the words wherever they are, in no order. Each read
# of a page finds about two thirds of its callouts, and not the same two thirds at another size, so the page the right
# way up is read again at `MORE_PAGE_DPIS` (on Spirit's A4 drawing 100007: 74 BOM numbers at 300 dpi, 91 at all three).
PAGE_DPI = 300
MORE_PAGE_DPIS = (200, 400)
# The page the right way up is read again with its lines made thinner by `THIN_POINTS` on each side, at each of
# `THIN_PAGE_DPIS`. A drawing whose numbers are drawn with lines (a CAD program's line font) draws its digits as thick as
# its part lines, and tesseract reads many of them at no size: on Spirit's sideways A4 drawings 598126, 525018, 595026
# and 535026, the import names 464 BOM numbers with the reads above, and 665 with the thin reads too.
THIN_PAGE_DPIS = (200, 250, 500)
THIN_POINTS = 0.3
SPARSE = "11"
PAGE_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Word:
	"""One word tesseract found on a page picture: its `text`, its `confidence` (0 to 100), and its `box` (x, y, w, h)
	in pixels from the picture's top left."""

	text: str
	confidence: float
	box: tuple


def available() -> bool:
	"""Whether the tesseract program is in the image."""
	return shutil.which("tesseract") is not None


def draw(paths: Sequence, box: tuple, dpi: int = DPI, padding: float = PADDING) -> Image.Image:
	"""The shapes of `paths` drawn alone, black on white, in a picture of `box` (left, top, right, bottom in page
	points) with a white border. A hole in a digit (the 0, 6, 8 and 9) is left white: each outline is drawn on its
	own layer and the layers are combined with exclusive-or, which is the even-odd fill rule."""
	scale = dpi / 72
	left, top = box[0] - padding, box[1] - padding
	width = max(1, round((box[2] - box[0] + 2 * padding) * scale))
	height = max(1, round((box[3] - box[1] + 2 * padding) * scale))
	ink = Image.new("1", (width, height), 0)
	for path in paths:
		for subpath in path.subpaths:
			points = _polygon(subpath, left, top, scale)
			if len(points) < 3:
				continue
			layer = Image.new("1", (width, height), 0)
			ImageDraw.Draw(layer).polygon(points, fill=1)
			ink = ImageChops.logical_xor(ink, layer)
	return ImageOps.invert(ink.convert("L"))


def _polygon(subpath: Sequence, left: float, top: float, scale: float) -> list:
	"""The outline as pixel points, with each curve cut into short straight pieces."""
	points, last = [], None
	for command in subpath:
		kind = command[0]
		if kind in ("M", "L"):
			last = command[1:3]
			points.append(last)
		elif kind == "C" and last is not None:
			x1, y1, x2, y2, x3, y3 = command[1:7]
			for step in range(1, CURVE_STEPS + 1):
				t = step / CURVE_STEPS
				u = 1 - t
				points.append(
					(
						u**3 * last[0] + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
						u**3 * last[1] + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3,
					)
				)
			last = (x3, y3)
	return [((x - left) * scale, (y - top) * scale) for x, y in points]


def read(image: Image.Image, dpi: int = DPI, digits_only: bool = True) -> str:
	"""What tesseract reads in one picture of `dpi`: one line, trimmed. Empty when it reads nothing. With
	`digits_only` False it may read any character, which shows a note such as "78(6PCS)" for what it is."""
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	# One thread for each tesseract: the work is spread over several of them instead.
	environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
	done = subprocess.run(
		["tesseract", "stdin", "stdout", "--psm", LINE, "--dpi", str(dpi), *(DIGITS if digits_only else ())],
		input=buffer.getvalue(),
		capture_output=True,
		timeout=TIMEOUT_SECONDS,
		env=environment,
		check=False,
	)
	return done.stdout.decode("utf-8", "replace").strip()


def thinned(image: Image.Image, dpi: int) -> Image.Image:
	"""The grey page picture of `dpi` with its black lines made `THIN_POINTS` thinner on each side."""
	radius = round(THIN_POINTS * dpi / 72)
	return image.filter(ImageFilter.MaxFilter(2 * radius + 1)) if radius else image


def read_words(image: Image.Image, dpi: int = PAGE_DPI, letters: str = "") -> list[Word]:
	"""The words tesseract finds on a page picture of `dpi`, each with its box: digits only, and `letters` (the letters
	that end a BOM number, such as the L of 51L)."""
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
	try:
		done = subprocess.run(
			[
				"tesseract",
				"stdin",
				"stdout",
				"--psm",
				SPARSE,
				"--dpi",
				str(dpi),
				DIGITS[0],
				DIGITS[1] + letters,
				"tsv",
			],
			input=buffer.getvalue(),
			capture_output=True,
			timeout=PAGE_TIMEOUT_SECONDS,
			env=environment,
			check=False,
		)
	except subprocess.TimeoutExpired:
		return []
	if done.returncode != 0:
		return []
	return parse_tsv(done.stdout.decode("utf-8", "replace"))


def parse_tsv(text: str) -> list[Word]:
	"""The words of tesseract's TSV output: a row of level 5 is a word, with its box and confidence in columns 7 to 12."""
	words = []
	for line in text.splitlines()[1:]:
		columns = line.split("\t")
		if len(columns) != 12 or columns[0] != "5" or not columns[11].strip():
			continue
		left, top, width, height = (int(value) for value in columns[6:10])
		words.append(Word(columns[11].strip(), float(columns[10]), (left, top, width, height)))
	return words
