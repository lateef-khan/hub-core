# License: MIT
"""Reading the number inside a callout whose digits are outlines, not text, and the numbers on a picture of a page.

A drawing program often turns every digit into a filled shape, so the PDF has no text to read. The shapes of one
callout are drawn alone, black on white and large, and tesseract (Apache-2.0) reads the picture. Drawing only the
callout's own shapes keeps the part lines that touch the number out of the picture: reading the whole drawing at once
found about 270 of 342 callouts, with junk. A page that is only a picture (a scan) has no shapes, so it is read whole.
Either way the result is a suggestion for a person to check, never a fact.

tesseract is a program in the image, not a Python package. Without it the import still places every box, and
the numbers are left for a person to type (`available`).
"""

import io
import os
import shutil
import subprocess
from collections.abc import Sequence

from PIL import Image, ImageChops, ImageDraw, ImageOps

# Pixels for each inch of the picture: 360 dpi, so a six point number is about 30 pixels tall, the height tesseract
# reads best. At 600 dpi it read "79" as "719" and "74" as "714".
DPI = 360
PADDING = 4.0
# Other sizes for a second look at a read that is not on the BOM. Tesseract's slips differ with the size and the
# border, so a number it misreads at one size is often right at another.
SECOND_LOOKS = ((240, 8.0), (240, 2.0), (300, 6.0))
CURVE_STEPS = 8
TIMEOUT_SECONDS = 20
PAGE_TIMEOUT_SECONDS = 300
# One line (page segmentation mode 7). One word (mode 8) dropped the first digit of "91" and "11". With the whitelist
# only the digits and the "~" and "-" of a range of parts are allowed.
LINE = "7"
SPARSE = "11"
DIGITS = ("-c", "tessedit_char_whitelist=0123456789~-")
# A scanned page is read at this resolution, and a word below this confidence (0 to 100) is not taken.
PAGE_DPI = 300
PAGE_MIN_CONFIDENCE = 60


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


def _run(image: Image.Image, mode: str, dpi: int, extra: Sequence[str], timeout: int) -> str:
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	# One thread for each tesseract: the work is spread over several of them instead.
	environment = {**os.environ, "OMP_THREAD_LIMIT": "1"}
	done = subprocess.run(
		["tesseract", "stdin", "stdout", "--psm", mode, "--dpi", str(dpi), *extra],
		input=buffer.getvalue(),
		capture_output=True,
		timeout=timeout,
		env=environment,
		check=False,
	)
	return done.stdout.decode("utf-8", "replace").strip()


def read(image: Image.Image, dpi: int = DPI, digits_only: bool = True) -> str:
	"""What tesseract reads in one picture of `dpi`: one line, trimmed. Empty when it reads nothing. With
	`digits_only` False it may read any character, which shows a note such as "78(6PCS)" for what it is."""
	return _run(image, LINE, dpi, DIGITS if digits_only else (), TIMEOUT_SECONDS)


def read_page(image: Image.Image, dpi: int = PAGE_DPI) -> list[tuple]:
	"""The words of a whole picture of a page that tesseract is sure of, as `(text, left, top, right, bottom)` in page
	points. For a scan: a page of outlines is read callout by callout instead."""
	table = _run(image, SPARSE, dpi, (*DIGITS, "tsv"), PAGE_TIMEOUT_SECONDS)
	scale = 72 / dpi
	words = []
	for line in table.splitlines()[1:]:
		cells = line.split("\t")
		if len(cells) < 12 or not cells[11].strip():
			continue
		try:
			confidence = float(cells[10])
			left, top, width, height = (int(cell) for cell in cells[6:10])
		except ValueError:
			continue
		if confidence >= PAGE_MIN_CONFIDENCE:
			words.append(
				(cells[11].strip(), left * scale, top * scale, (left + width) * scale, (top + height) * scale)
			)
	return words
