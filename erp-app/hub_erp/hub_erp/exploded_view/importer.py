# License: MIT
"""The import: a drawing PDF in, the web drawing and the callouts out. Plain functions, with no Frappe in them.

`run` reads the PDF's first page and gives back the SVG, the motion PNG and the callouts, each with its box, its
leader ends and a suggested number. The vector data comes first: the text layer when the numbers are text, else the
callouts' outline shapes, whose boxes are exact. OCR reads only what the vector data cannot say, and only as a suggestion.
A page with no drawn lines (an image-only PDF, such as a scan, even with a text layer) is not supported, and the import
says so.

The BOM's numbers (`known`) help the OCR: a read that is not a BOM number is tried again at other sizes, and a slip of
one character ("719" for 79) is put right when one BOM number is meant. The raw read stays beside the suggestion.
"""

import json
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from hub_erp.exploded_view import callouts as co
from hub_erp.exploded_view import ocr, pdf_page, raster, svg
from hub_erp.exploded_view.rule import callout_key

MAX_WORKERS = 4
# A new callout whose box is this much inside a kept one is the same callout.
SAME_CALLOUT = 0.5
# A shape this many times wider than it is tall, which reads as words, is a note and not a number: "100" is 2 times.
NOTE_ASPECT = 4.5
# The `text` of a shape that is a note and not a callout, until the notes are taken out.
_DROP = "\0"

ShapeReader = Callable[..., str]


@dataclass
class Result:
	"""What one import made. `callouts` are in reading order and each has a `text` (`UNREAD` when none was read)."""

	width: float
	height: float
	svg: str
	png: bytes
	png_size: tuple
	callouts: list = field(default_factory=list)
	leader_width: float | None = None
	ocr_ran: bool = False
	skipped: int = 0
	page_count: int = 1
	text_objects: int = 0
	annotations: int = 0
	images: int = 0
	path_count: int = 0
	svg_is_picture: bool = False


def run(
	source: bytes,
	known: frozenset | set = frozenset(),
	read_shape: ShapeReader | None = None,
	max_svg_bytes: int = svg.MAX_BYTES,
) -> Result:
	"""Import the first page of the PDF in `source`. `known` are the callout numbers the BOM has. `read_shape` is
	how a callout's outlines are read, `read_shape(paths, box, dpi=, padding=, digits_only=) -> str`; the default draws
	them and asks tesseract, and is used only when tesseract is in the image. The SVG is the page's picture when its
	lines would make an SVG of more than `max_svg_bytes`."""
	page = pdf_page.read_page(source)
	if not page.paths:
		raise pdf_page.PdfError(
			"Not supported: image-only PDF. The page has no drawn lines to make the drawing from."
		)
	known = {callout_key(number) for number in known}
	found = co.on_page(page, co.find_text_callouts(page))
	outlines = [
		callout
		for callout in co.on_page(page, co.find_outline_callouts(page))
		if not _overlaps_any(callout, found)
	]
	png, *size = raster.motion_png(source, page.width, page.height)
	drawing = svg.build(page)
	too_big = len(drawing) > max_svg_bytes
	if too_big:
		drawing = svg.picture(page, png)
	result = Result(
		width=page.width,
		height=page.height,
		svg=drawing,
		png=png,
		png_size=tuple(size),
		page_count=page.page_count,
		text_objects=page.text_object_count,
		annotations=page.annotation_count,
		images=page.image_count,
		path_count=len(page.paths),
		svg_is_picture=too_big,
	)
	reader = read_shape or (_tesseract_reader if ocr.available() else None)
	if outlines and reader:
		result.ocr_ran = True
		result.skipped = _read_outlines(outlines, known, reader)
		outlines = [callout for callout in outlines if callout.text != _DROP]
	co.clip_to_page(page, found + outlines)
	result.callouts = sorted(
		found + outlines, key=lambda callout: (round(callout.box[1] / 6), callout.box[0])
	)
	result.leader_width = co.attach_leaders(page, result.callouts)
	for callout in result.callouts:
		callout.paths = []
	return result


def _overlaps_any(callout, others) -> bool:
	return any(_overlap(callout.box, other.box) >= SAME_CALLOUT for other in others)


def _overlap(a, b) -> float:
	"""The share of the smaller box that the two boxes (x, y, w, h) have in common."""
	width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
	height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
	if width <= 0 or height <= 0:
		return 0.0
	return width * height / min(a[2] * a[3], b[2] * b[3])


def _tesseract_reader(paths, box, dpi=ocr.DPI, padding=ocr.PADDING, digits_only=True) -> str:
	return ocr.read(
		ocr.draw(paths, (box[0], box[1], box[0] + box[2], box[1] + box[3]), dpi, padding), dpi, digits_only
	)


def _read_outlines(callouts, known, read_shape) -> int:
	"""Fill `text` and `ocr_text` of each outline callout. Callouts drawn with the same outlines name the same
	number, so each distinct shape is read once. Returns how many shapes were text and not a number (a note on the
	drawing), which are marked `_DROP`."""
	groups = {}
	for callout in callouts:
		groups.setdefault(_signature(callout), []).append(callout)
	shapes = [members[0] for members in groups.values()]
	reads = _map(lambda shape: read_shape(shape.paths, shape.box), shapes)
	skipped = 0
	for shape, members, raw in zip(shapes, groups.values(), reads):
		text, source = _settle(shape, raw, known, read_shape)
		for member in members:
			member.ocr_text = raw
			member.text = text
			member.fixed = bool(known) and source in ("fixed", "second look")
		if text == _DROP:
			skipped += len(members)
	return skipped


def _settle(shape, raw, known, read_shape) -> tuple[str, str]:
	"""The number to suggest for one shape, from the first read, and how it was got: "read", "fixed" (a slip put right
	by the BOM) or "second look". `_DROP` for a shape that is a note, not a number.

	A read that is a number, and a BOM number when there is a BOM, is taken as it is. Otherwise the shape is read
	again without the digit limit: a note ("Bearing seat", "15 -(106PCS)") shows itself for what it is, and a number
	with a note beside it ("78(6PCS)") gives its number. Then a slip is put right by the BOM, and last the shape is read
	at other sizes."""
	number = co.number_of(raw)
	if number and (not known or number in known):
		return number, "read"
	loose = read_shape(shape.paths, shape.box, digits_only=False)
	noted = co.number_of(loose)
	if noted and (not known or noted in known):
		return noted, "read"
	if (
		sum(character.isalpha() for character in loose) >= 2
		and not noted
		and shape.box[2] >= NOTE_ASPECT * shape.box[3]
	):
		return _DROP, "note"
	fixed = co.fit_to_bom(raw, known)
	if fixed:
		return fixed, "fixed"
	for dpi, padding in ocr.SECOND_LOOKS:
		again = co.number_of(read_shape(shape.paths, shape.box, dpi=dpi, padding=padding))
		if again and (not known or again in known):
			return again, "second look"
	return (number or co.UNREAD), "read"


def _signature(callout) -> tuple:
	"""A callout's outlines with their place taken away: the same digits in the same font give the same signature."""
	left, top = callout.box[0], callout.box[1]
	return tuple(
		tuple(
			tuple(
				(
					command[0],
					*(
						round(value - (left if index % 2 == 0 else top), 1)
						for index, value in enumerate(command[1:])
					),
				)
				for command in subpath
			)
			for subpath in path.subpaths
		)
		for path in sorted(callout.paths, key=lambda path: path.box[0])
	)


def _map(function, items) -> list:
	with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
		return list(pool.map(function, items))


# --- The hotspot rows, and the report ---------------------------------------------------------------------------


def to_rows(result: Result) -> list[dict]:
	"""The callouts as Exploded View Hotspot rows: none of them checked. A JSON field takes text, not a list."""
	return [
		{
			"callout_number": callout.text,
			"x": round(callout.box[0], 2),
			"y": round(callout.box[1], 2),
			"w": round(callout.box[2], 2),
			"h": round(callout.box[3], 2),
			"anchors": json.dumps(callout.anchors),
			"source": callout.source + (", fixed to a BOM number" if callout.fixed else ""),
			"ocr_text": callout.ocr_text,
			"checked": 0,
		}
		for callout in result.callouts
	]


def rows_beside(checked: list[dict], new: list[dict]) -> list[dict]:
	"""A second import of the same drawing: the new rows that are not on top of a row a person has checked. `checked` are
	the boxes (`x`, `y`, `w`, `h`) of those rows, which stay as they are."""
	return [row for row in new if not any(_overlap(_box(row), _box(old)) >= SAME_CALLOUT for old in checked)]


def _box(row) -> tuple:
	return (row["x"], row["y"], row["w"], row["h"])


def describe(result: Result, known: set | frozenset, field_name: str = "") -> list[str]:
	"""The import report: what was found, and what a person must look at. One line each."""
	known = {callout_key(number) for number in known}
	callouts = result.callouts
	by_source = Counter(callout.source for callout in callouts)
	lines = [f"Page: {result.width:.2f} by {result.height:.2f} points. Drawing paths: {result.path_count}."]
	if result.page_count > 1:
		lines.append(f"The PDF has {result.page_count} pages. Only page 1 was read.")
	sources = ", ".join(f"{count} from {source.lower()}" for source, count in sorted(by_source.items()))
	lines.append(f"Callouts found: {len(callouts)}" + (f" ({sources})." if sources else "."))
	if not callouts:
		lines.append("No callout was found. Place the boxes by hand.")
	lines.append(_ocr_line(result, callouts))
	if callouts:
		anchored = sum(1 for callout in callouts if callout.anchors)
		width = f" (stroke width {result.leader_width:g})" if result.leader_width else ""
		lines.append(f"Leader lines: found for {anchored} of {len(callouts)} callouts{width}.")
	lines += _match_lines(callouts, known, field_name)
	if result.svg_is_picture:
		lines.append(
			f"The drawing's {result.path_count} lines are too many for an SVG file (a scan traced to tiny squares, for "
			"example). The SVG is a picture of the page instead of its lines."
		)
	if result.text_objects or result.images or result.annotations:
		lines.append(
			f"Left out of the SVG: {result.text_objects} text objects, {result.images} pictures and "
			f"{result.annotations} annotations (a stamp, for example). The SVG holds only the page's drawn lines and shapes."
		)
	return [line for line in lines if line]


def _ocr_line(result, callouts) -> str:
	if not callouts:
		return ""
	if not result.ocr_ran:
		unread = sum(1 for callout in callouts if callout.text == co.UNREAD)
		if unread:
			return f"OCR is not installed in this image: {unread} callouts have no number ({co.UNREAD}). Type them."
		return ""
	fixed = sum(1 for callout in callouts if callout.fixed)
	unread = sum(1 for callout in callouts if callout.text == co.UNREAD)
	line = f"Numbers read by OCR are suggestions: check them. {fixed} were put right to a BOM number."
	if unread:
		line += f" {unread} could not be read ({co.UNREAD})."
	if result.skipped:
		line += f" {result.skipped} shapes were text, not a number, and were left out."
	return line


def _match_lines(callouts, known, field_name) -> list[str]:
	if not known:
		where = f" in the BOM Item field {field_name}" if field_name else ""
		return [f"No BOM numbers to match{where}: nothing was matched to a BOM line."]
	numbers = Counter(callout.text for callout in callouts if callout.text != co.UNREAD)
	matched = sum(count for number, count in numbers.items() if number in known)
	named = len([number for number in numbers if number in known])
	lines = [
		f"Matched to BOM lines: {matched} of {len(callouts)} callouts ({named} of the BOM's {len(known)} numbers)."
	]
	unmatched = sorted((number for number in numbers if number not in known), key=_sort_key)
	if unmatched:
		lines.append(
			"Not on the BOM (no line to match): " + ", ".join(f"{n} ({numbers[n]})" for n in unmatched) + "."
		)
	missing = sorted(known - set(numbers), key=_sort_key)
	if missing:
		lines.append("On the BOM but with no callout: " + ", ".join(missing) + ".")
	return lines


def _sort_key(number: str) -> tuple:
	return tuple(int(part) if part.isdigit() else 0 for part in number.split("-")), number
