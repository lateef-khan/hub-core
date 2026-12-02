# License: MIT
"""One PDF page read as plain data: its size, its vector paths, and how much else it holds.

The reader is pypdfium2 (PDFium: BSD-3 and Apache-2.0). The framework version 16 already installs it, so the image needs nothing
more. The importer must not use an AGPL library such as PyMuPDF. Nothing here touches the framework.

Every number leaves this module in the page's own space: PDF points, the origin at the top left, y growing
downward, as the hotspots are stored. A path's points are already moved by its own matrix and the matrices of the
forms it sits in, and by the page's crop box and rotation.
"""

import ctypes
import math
from dataclasses import dataclass, field

import pypdfium2 as pdfium
from pypdfium2 import raw

# PDFium's path segment types, and its draw modes for fill.
LINETO, BEZIERTO, MOVETO = 0, 1, 2
FILL_NONE, FILL_EVEN_ODD = 0, 1
# The deepest form (a drawing inside a drawing) the reader goes into.
MAX_DEPTH = 15
# A subpath whose points are all this close to one line, as a share of its length, has no area.
FLAT = 1e-4


@dataclass(frozen=True)
class Path:
	"""One painted path. `subpaths` are lists of `("M", x, y)`, `("L", x, y)`, `("C", x1, y1, x2, y2, x, y)` and
	`("Z",)` commands. `fill` and `stroke` are `(r, g, b, a)` with each 0 to 255, or None when not painted."""

	subpaths: list
	fill: tuple | None
	stroke: tuple | None
	width: float
	dash: tuple
	cap: int
	join: int
	even_odd: bool
	box: tuple

	@property
	def is_glyph_like(self) -> bool:
		"""A filled shape with no visible outline: how a drawing program stores a letter or a number."""
		return self.fill is not None and (self.stroke is None or self.width <= 0)


@dataclass
class Page:
	"""A page: `width` and `height` in points, its `paths` in painting order, and what the SVG leaves out."""

	width: float
	height: float
	paths: list = field(default_factory=list)
	text_chars: list = field(default_factory=list)
	image_count: int = 0
	text_object_count: int = 0
	annotation_count: int = 0
	page_count: int = 1


class PdfError(Exception):
	"""The file is not a PDF the importer can read. The message is for the person who attached it."""


def read_page(source: bytes, index: int = 0, turn: int = 0) -> Page:
	"""Page `index` of the PDF in `source`, turned `turn` degrees clockwise more than it is shown (see `orientation`)."""
	try:
		pdf = pdfium.PdfDocument(source)
	except pdfium.PdfiumError as error:
		raise PdfError(f"The file is not a readable PDF ({error}).") from error
	try:
		count = len(pdf)
		if not count:
			raise PdfError("The PDF has no pages.")
		page = pdf[index]
		try:
			return _read(page, count, turn)
		finally:
			page.close()
	finally:
		pdf.close()


def _read(page, page_count: int, turn: int = 0) -> Page:
	left, bottom, right, top = page.get_cropbox()
	rotation = (page.get_rotation() + turn) % 360
	to_page = _page_transform(left, bottom, right, top, rotation)
	width, height = page.get_size()
	if turn in (90, 270):
		width, height = height, width
	result = Page(width=width, height=height, page_count=page_count)
	for obj in page.get_objects(max_depth=MAX_DEPTH):
		if obj.type == raw.FPDF_PAGEOBJ_PATH:
			path = _read_path(obj, to_page)
			if path is not None:
				result.paths.append(path)
		elif obj.type == raw.FPDF_PAGEOBJ_IMAGE:
			result.image_count += 1
		elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
			result.text_object_count += 1
	result.annotation_count = max(0, raw.FPDFPage_GetAnnotCount(page.raw))
	result.text_chars = _read_text_chars(page, to_page)
	return result


def _page_transform(left, bottom, right, top, rotation):
	"""A function from a point of the page's user space to the page as shown: points from the top left."""
	width, height = right - left, top - bottom

	def upright(x, y):
		return x - left, height - (y - bottom)

	if rotation == 90:
		return lambda x, y: (height - upright(x, y)[1], upright(x, y)[0])
	if rotation == 180:
		return lambda x, y: (width - upright(x, y)[0], height - upright(x, y)[1])
	if rotation == 270:
		return lambda x, y: (upright(x, y)[1], width - upright(x, y)[0])
	return upright


def _chain(obj) -> list:
	"""The matrices from the object out to the page: its own, then each form it sits in."""
	matrices, current = [], obj
	while isinstance(current, pdfium.PdfObject):
		matrices.append(current.get_matrix())
		current = current.parent
	return matrices


def _read_path(obj, to_page) -> Path | None:
	segment_count = raw.FPDFPath_CountSegments(obj.raw)
	if segment_count <= 0:
		return None
	matrices = _chain(obj)

	def place(x, y):
		for matrix in matrices:
			x, y = matrix.on_point(x, y)
		return to_page(x, y)

	fill_mode, stroked = ctypes.c_int(), ctypes.c_int()
	raw.FPDFPath_GetDrawMode(obj.raw, fill_mode, stroked)
	fill = _colour(raw.FPDFPageObj_GetFillColor, obj) if fill_mode.value != FILL_NONE else None
	stroke = _colour(raw.FPDFPageObj_GetStrokeColor, obj) if stroked.value else None
	if fill is None and stroke is None:
		return None
	scale = _scale(matrices)
	width = ctypes.c_float()
	raw.FPDFPageObj_GetStrokeWidth(obj.raw, width)
	subpaths = _subpaths(obj, segment_count, place)
	if not subpaths:
		return None
	if fill is not None and (stroke is None or width.value <= 0) and all(_is_flat(sub) for sub in subpaths):
		# A filled shape with no area (a straight line, a point) and no outline paints nothing in an SVG, which draws no
		# line of width 0. Some drawing programs write hairlines as such fills, by the hundred thousand, and they are no
		# callout's digits.
		return None
	xs = [point for sub in subpaths for command in sub for point in command[1::2]]
	ys = [point for sub in subpaths for command in sub for point in command[2::2]]
	return Path(
		subpaths=subpaths,
		fill=fill,
		stroke=stroke,
		width=width.value * scale,
		dash=tuple(value * scale for value in _dash(obj)),
		cap=raw.FPDFPageObj_GetLineCap(obj.raw),
		join=raw.FPDFPageObj_GetLineJoin(obj.raw),
		even_odd=fill_mode.value == FILL_EVEN_ODD,
		box=(min(xs), min(ys), max(xs), max(ys)),
	)


def _is_flat(subpath) -> bool:
	"""Whether all of a subpath's points, curve handles included, lie on one line: then it has no area. A shape that crosses
	itself (a bow-tie) has area, though its signed area is 0."""
	points = [(command[i], command[i + 1]) for command in subpath for i in range(1, len(command) - 1, 2)]
	x0, y0 = points[0]
	fx, fy = max(points, key=lambda point: math.hypot(point[0] - x0, point[1] - y0))
	length = math.hypot(fx - x0, fy - y0)
	return all(abs((x - x0) * (fy - y0) - (y - y0) * (fx - x0)) <= FLAT * length * length for x, y in points)


def _scale(matrices) -> float:
	"""How much the matrices grow a length, so a line width and a dash are read in page points."""
	scale = 1.0
	for matrix in matrices:
		a, b, c, d, _e, _f = matrix.get()
		scale *= abs(a * d - b * c) ** 0.5 or 1.0
	return scale


def _colour(getter, obj) -> tuple:
	r, g, b, a = (ctypes.c_uint() for _ in range(4))
	getter(obj.raw, r, g, b, a)
	return (r.value, g.value, b.value, a.value)


def _dash(obj) -> list:
	count = raw.FPDFPageObj_GetDashCount(obj.raw)
	if count <= 0:
		return []
	values = (ctypes.c_float * count)()
	raw.FPDFPageObj_GetDashArray(obj.raw, values, count)
	return list(values)


def _subpaths(obj, count, place) -> list:
	"""The segments as subpaths. PDFium gives a curve as three consecutive BEZIERTO points."""
	subpaths, current, pending = [], None, []
	for index in range(count):
		segment = raw.FPDFPath_GetPathSegment(obj.raw, index)
		x, y = ctypes.c_float(), ctypes.c_float()
		raw.FPDFPathSegment_GetPoint(segment, x, y)
		kind = raw.FPDFPathSegment_GetType(segment)
		point = place(x.value, y.value)
		if kind == MOVETO:
			current = [("M", *point)]
			subpaths.append(current)
			pending = []
		elif current is None:
			continue
		elif kind == LINETO:
			current.append(("L", *point))
		elif kind == BEZIERTO:
			pending.append(point)
			if len(pending) == 3:
				current.append(("C", *pending[0], *pending[1], *pending[2]))
				pending = []
		if raw.FPDFPathSegment_GetClose(segment) and current is not None:
			current.append(("Z",))
	return [sub for sub in subpaths if len(sub) > 1]


def _read_text_chars(page, to_page) -> list:
	"""The characters of the page's text layer in the order the PDF writes them, each as `(character, left, top, right,
	bottom, string)` in page points. The box is the character's ink. A font's own box for a character can be far from it:
	some drawings' fonts give each digit a box 120 points tall, and a tightly set "18" has boxes that overlap. `string`
	counts the strings the PDF writes: PDFium puts a space or a line break of its own between two of them."""
	chars, string = [], 0
	text = page.get_textpage()
	try:
		for index in range(text.count_chars()):
			character = text.get_text_range(index, 1)
			if not character.strip() or raw.FPDFText_IsGenerated(text.raw, index) == 1:
				string += 1
				continue
			left, bottom, right, top = text.get_charbox(index)
			(x0, y0), (x1, y1) = to_page(left, bottom), to_page(right, top)
			chars.append((character, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), string))
	finally:
		text.close()
	return chars
