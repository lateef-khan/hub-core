# License: MIT
"""The import: a drawing PDF in, the web drawing and the callouts out. Plain functions, with no Frappe in them.

`run` reads the PDF's first page and gives back the SVG, the motion PNG and the callouts, each with its box, its
leader ends and a suggested number. The vector data comes first: the text layer when the numbers are text, else the
callouts' outline shapes, whose boxes are exact. OCR reads only what the vector data cannot say, and only as a suggestion.

The page is also read whole, as a picture, by OCR. That read says which way up the drawing is: a drawing drawn
sideways on its page is read turned upright (`orientation`), and its hotspots are turned back to the page. And it finds
the numbers the vector data has no shapes for: numbers drawn with lines, and every number of an image-only PDF (a
scan). Those callouts are taken when they name more of the BOM's numbers than the vector data's do.

The BOM's numbers (`known`) help the OCR: a read that is not a BOM number is tried again at other sizes, and a slip of
one character ("719" for 79) is put right when one BOM number is meant. The raw read stays beside the suggestion.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from itertools import pairwise

from hub_erp.exploded_view import callouts as co
from hub_erp.exploded_view import ocr, orientation, pdf_page, raster, svg
from hub_erp.exploded_view.rule import callout_key, match_key

MAX_WORKERS = 4
# A new callout whose box is this much inside a kept one is the same callout.
SAME_CALLOUT = 0.5
# The share of the page picture's BOM numbers that must be in the place of a small black shape for the shapes to be taken
# as the callouts, judged on at least this many numbers. On Dyaco's drawings 85 % to 95 % are; on a drawing whose numbers
# are drawn with lines and whose bolt heads are small black shapes, none.
MIN_AGREEMENT = 0.3
MIN_WORDS_TO_JUDGE = 10
# Digits this far apart (a share of their height) that the page picture reads as one number are one callout.
JOIN_BY_WORD_GAP = 0.6
# A shape this many times wider than it is tall, which reads as words, is a note and not a number: "100" is 2 times.
NOTE_ASPECT = 4.5
# The `text` of a shape that is a note and not a callout, until the notes are taken out.
_DROP = "\0"

ShapeReader = Callable[..., str]
WordReader = Callable[..., list]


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
	turn: int = 0
	not_callouts: int = 0


def run(
	source: bytes,
	known: frozenset | set = frozenset(),
	read_shape: ShapeReader | None = None,
	read_words: WordReader | None = None,
	max_svg_bytes: int = svg.MAX_BYTES,
	chosen_turn: int | None = None,
) -> Result:
	"""Import the first page of the PDF in `source`. `known` are the callout numbers the BOM has. `read_shape` is
	how a callout's outlines are read, `read_shape(paths, box, dpi=, padding=, digits_only=) -> str`, and `read_words`
	how the page picture is read, `read_words(image, dpi) -> [ocr.Word]`; the defaults ask tesseract, and are used only
	when tesseract is in the image. `chosen_turn` is the turn a person chose on the form (0, 90, 180 or 270): the page is
	read at it, and the vote of OCR on the way up is skipped. The SVG is the page's picture when the page has no drawn lines, or when its lines
	would make an SVG of more than `max_svg_bytes`."""
	page = pdf_page.read_page(source)
	if not page.paths and not page.image_count:
		raise pdf_page.PdfError("Not supported: the page is empty. It has no drawn lines and no picture.")
	known = {callout_key(number) for number in known}
	letters = co.suffixes(known)
	tesseract = ocr.available()
	read_shape = read_shape or (_tesseract_reader if tesseract else None)
	read_words = read_words or (partial(ocr.read_words, letters=letters) if tesseract else None)
	if not page.paths and not read_words:
		raise pdf_page.PdfError(
			"Not supported here: image-only PDF. The page is a picture, and OCR (tesseract) is not installed to read it."
		)
	turns = orientation.TURNS if chosen_turn is None else (chosen_turn,)
	words = _page_words(source, page.width, read_words, known, turns) if read_words else {}
	if chosen_turn is None:
		turn = orientation.choose({turn: _named(callouts, known) for turn, callouts in words.items()})
	else:
		turn = chosen_turn
	work = pdf_page.read_page(source, turn=turn) if turn else page
	found = co.on_page(work, co.find_text_callouts(work, letters))
	outlines = [
		callout
		for callout in co.on_page(work, co.find_outline_callouts(work))
		if not _overlaps_any(callout, found)
	]
	png, *size = raster.motion_png(source, page.width, page.height)
	drawing = svg.build(page) if page.paths else svg.picture(page, png)
	too_big = bool(page.paths) and len(drawing) > max_svg_bytes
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
		turn=turn,
	)
	if read_words:
		words = co.on_page(
			work, _vote(words[turn] + _more_words(source, page.width, read_words, known, turn))
		)
		agree = not outlines or _agree(outlines, found, words, known)
		if not agree:
			under = [outline for outline in outlines if _under_a_number(outline, words, known)]
			result.not_callouts, outlines = len(outlines) - len(under), under
	if outlines and read_shape:
		result.ocr_ran = True
		result.skipped = _read_outlines(outlines, known, read_shape)
		outlines = [callout for callout in outlines if callout.text != _DROP]
	if read_words:
		outlines = _join_by_words(outlines, words, known)
		if not agree:
			alike = [outline for outline in outlines if _read_alike(outline, words)]
			result.not_callouts, outlines = result.not_callouts + len(outlines) - len(alike), alike
		_second_opinion(outlines, words, known)
	callouts = found + outlines
	pictured = (
		[
			word
			for word in words
			if not any(_same_place(word.box, c.box) or _within(word.box, c.box) for c in callouts)
		]
		if read_words
		else []
	)
	if pictured and (not page.paths or _more_named(pictured, callouts, known)):
		result.ocr_ran = True
		callouts += pictured
	result.callouts = sorted(callouts, key=lambda callout: (round(callout.box[1] / 6), callout.box[0]))
	result.leader_width = co.attach_leaders(work, result.callouts)
	for callout in result.callouts:
		callout.paths = []
		if turn:
			_turn_back(callout, turn, page.width, page.height)
	result.callouts = co.on_page(page, result.callouts)
	co.clip_to_page(page, result.callouts)
	return result


def _page_words(source, width, read_words, known, turns=orientation.TURNS) -> dict:
	"""The callouts OCR finds on the page picture, at each of `turns`, in that turn's points. `width` is the page's, in
	points."""
	picture, scale = _picture(source, width, ocr.PAGE_DPI)
	reads = _map(lambda turn: read_words(raster.turned(picture, turn), round(scale * 72)), turns)
	return {turn: co.find_word_callouts(words, scale, known) for turn, words in zip(turns, reads)}


def _more_words(source, width, read_words, known, turn) -> list:
	"""The callouts OCR finds on the page picture turned by `turn`, read again at each of `ocr.MORE_PAGE_DPIS`, and with
	its lines made thinner at each of `ocr.THIN_PAGE_DPIS`. The pictures are drawn one after the other (PDFium must not be
	used by two threads at once), and read side by side."""
	dpis = sorted({*ocr.MORE_PAGE_DPIS, *ocr.THIN_PAGE_DPIS})
	pictures = dict(zip(dpis, (_picture(source, width, dpi) for dpi in dpis), strict=True))
	reads = [(dpi, False) for dpi in ocr.MORE_PAGE_DPIS] + [(dpi, True) for dpi in ocr.THIN_PAGE_DPIS]

	def read(how):
		dpi, thin = how
		picture, scale = pictures[dpi]
		dpi = round(scale * 72)
		image = raster.turned(picture, turn)
		image = ocr.thinned(image, dpi) if thin else image
		return co.find_word_callouts(read_words(image, dpi), scale, known)

	return [callout for callouts in _map(read, reads) for callout in callouts]


def _picture(source, width, dpi) -> tuple:
	"""The page picture at `dpi` (less for a very large page), and its pixels for each point."""
	picture = raster.page_picture(source, dpi)
	return picture, picture.width / width


def _vote(reads) -> list:
	"""One callout for each place the reads of the page found one: the number most reads there agree on, and of those
	the read OCR was surest of. A lone digit that one read alone finds, and OCR is not sure of (`co.MIN_CONFIDENCE`), is
	no callout: it is what OCR reads in a bolt head or a part's corner."""
	places = []
	for callout in sorted(reads, key=lambda callout: -callout.confidence):
		place = next((place for place in places if _overlap(place[0].box, callout.box) >= SAME_CALLOUT), None)
		if place is None:
			places.append([callout])
		else:
			place.append(callout)
	chosen = []
	for place in places:
		votes = Counter(callout.text for callout in place)
		best = max(place, key=lambda callout: (votes[callout.text], callout.confidence))
		if len(best.text) > 1 or votes[best.text] > 1 or best.confidence >= co.MIN_CONFIDENCE:
			chosen.append(best)
	return chosen


def _agree(outlines, found, words, known) -> bool:
	"""Whether the small black shapes are the drawing's callouts: at least `MIN_AGREEMENT` of the BOM numbers the page
	picture reads, leaving out those at a callout of the text layer (`found`), are in the same place as one of them. A drawing whose numbers are drawn with lines may have many small
	black shapes that are no number (bolt heads, arrow heads), and they are where the picture reads nothing. With few
	words to judge by, the shapes are taken."""
	sure = [
		word
		for word in words
		if (not known or word.text in known)
		and not any(_same_place(word.box, callout.box) for callout in found)
	]
	if len(sure) < MIN_WORDS_TO_JUDGE:
		return True
	agreeing = sum(1 for word in sure if any(_same_place(word.box, outline.box) for outline in outlines))
	return agreeing >= MIN_AGREEMENT * len(sure)


def _under_a_number(outline, words, known) -> bool:
	"""Whether the shape is inside a BOM number the page picture reads."""
	return any(word.text in known and _overlap(word.box, outline.box) >= SAME_CALLOUT for word in words)


def _read_alike(callout, words) -> bool:
	"""Whether the callout's own read (its shapes' reads put together, for a joined one) is the number the page picture
	reads in its place: the shapes of a number whose digits are set apart ("29" and "8" of 29-8), and not pieces of a
	number drawn with lines, which OCR reads as nothing or as other digits."""
	own = callout.ocr_text.replace("-", "").replace("~", "")
	return any(
		word.text.replace("-", "") == own and _overlap(word.box, callout.box) >= SAME_CALLOUT
		for word in words
	)


def _join_by_words(outlines, words, known) -> list:
	"""The outline callouts, where the page picture reads one BOM number over several of them, joined into one callout
	of that number. A drawing that sets its digits far apart has each digit as a callout of its own ("1" and "2" for 12);
	the joined one keeps their reads, put together, in `ocr_text`. Only digits close beside each other are joined: two
	callouts a space apart that OCR reads as one number are left as they are."""
	if not known:
		return outlines
	joined, taken = [], set()
	for word in words:
		if word.text not in known or len(word.text) < 2:
			continue
		inside = sorted(
			(
				index
				for index, callout in enumerate(outlines)
				if index not in taken and _overlap(word.box, callout.box) >= SAME_CALLOUT
			),
			key=lambda index: outlines[index].box[0],
		)
		members = [outlines[index] for index in inside]
		if len(members) < 2 or not _close_beside(members):
			continue
		taken.update(inside)
		left, top = min(c.box[0] for c in members), min(c.box[1] for c in members)
		right = max(c.box[0] + c.box[2] for c in members)
		bottom = max(c.box[1] + c.box[3] for c in members)
		joined.append(
			co.Callout(
				box=(left, top, right - left, bottom - top),
				text=word.text,
				ocr_text="".join(callout.ocr_text for callout in members),
				fixed=True,
				paths=[path for callout in members for path in callout.paths],
			)
		)
	return [callout for index, callout in enumerate(outlines) if index not in taken] + joined


def _close_beside(callouts) -> bool:
	"""Whether the callouts, left to right, are on one line with each gap less than `JOIN_BY_WORD_GAP` of their height."""
	height = max(callout.box[3] for callout in callouts)
	for left, right in pairwise(callouts):
		if right.box[0] - (left.box[0] + left.box[2]) > JOIN_BY_WORD_GAP * height:
			return False
		if abs((right.box[1] + right.box[3] / 2) - (left.box[1] + left.box[3] / 2)) > height / 2:
			return False
	return True


def _second_opinion(outlines, words, known) -> None:
	"""An outline callout OCR left unread, or read as a number the BOM does not have, takes the BOM number the page
	picture's read has in the same place (each box is at least half inside the other). Its own read stays in
	`ocr_text`."""
	if not known:
		return
	for callout in outlines:
		if callout.text in known:
			continue
		other = next(
			(word for word in words if word.text in known and _same_place(word.box, callout.box)), None
		)
		if other is not None:
			callout.text, callout.fixed = other.text, True


def _more_named(pictured, callouts, known) -> bool:
	"""Whether the page picture's callouts name more of the BOM's numbers than the vector data's; with no BOM, whether
	the vector data has no callouts at all."""
	return _named(pictured, known) > _named(callouts, known) if known else not callouts


def _named(callouts, known) -> int:
	"""How many of the BOM's numbers the callouts name; with no BOM, how many distinct numbers."""
	numbers = {callout.text for callout in callouts if callout.text != co.UNREAD}
	return len(numbers & known) if known else len(numbers)


def _turn_back(callout, turn, width, height) -> None:
	"""Put the callout's box and leader ends, found on the page turned by `turn`, back on the page as it is."""
	callout.box = orientation.box_back(turn, width, height, callout.box)
	point = orientation.back(turn, width, height)
	callout.anchors = [[round(value, 1) for value in point(*anchor)] for anchor in callout.anchors]


def _overlaps_any(callout, others) -> bool:
	return any(_overlap(callout.box, other.box) >= SAME_CALLOUT for other in others)


def _within(a, b) -> bool:
	"""Whether box `a` is no bigger than box `b` and at least half inside it: a read of part of a number already found
	("10" in the 101 of the text layer)."""
	return a[2] * a[3] <= b[2] * b[3] and _overlap(a, b) >= SAME_CALLOUT


def _same_place(a, b) -> bool:
	"""Whether each of the boxes (x, y, w, h) is at least half inside the other: a word over two callouts is in the
	place of neither."""
	return _overlap(a, b) * min(a[2] * a[3], b[2] * b[3]) >= SAME_CALLOUT * max(a[2] * a[3], b[2] * b[3])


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
	letters = co.suffixes(known)
	number = co.number_of(raw, letters)
	if number and (not known or number in known):
		return number, "read"
	loose = read_shape(shape.paths, shape.box, digits_only=False)
	noted = co.number_of(loose, letters)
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
	if not result.path_count:
		lines.append(
			"The page is a picture (an image-only PDF, such as a scan). OCR found the callouts on it: check the boxes "
			"as well as the numbers. The SVG holds the picture."
		)
	if result.not_callouts:
		lines.append(
			f"{result.not_callouts} small black shapes (or groups of them) were not taken as callouts: the numbers OCR "
			"read on the page picture are not where they are, or are not what they read as."
		)
	if result.turn:
		if result.turn == 180:
			lines.append(
				"The drawing is drawn upside down on the page: it was read turned half a turn. "
				"The hotspots are on the page as it is, and the viewer shows the page turned upright."
			)
		else:
			way = "clockwise" if result.turn == 90 else "anticlockwise"
			lines.append(
				f"The drawing is drawn sideways on the page: it was read turned a quarter {way}. "
				"The hotspots are on the page as it is, and the viewer shows the page turned upright."
			)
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
	pictures = result.images if result.path_count else 0
	if result.text_objects or pictures or result.annotations:
		lines.append(
			f"Left out of the SVG: {result.text_objects} text objects, {pictures} pictures and "
			f"{result.annotations} annotations (a stamp, for example)."
			+ (" The SVG holds only the page's drawn lines and shapes." if result.path_count else "")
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
	bom_keys = {match_key(number) for number in known}
	drawn_keys = {match_key(number) for number in numbers}
	matched = sum(count for number, count in numbers.items() if match_key(number) in bom_keys)
	missing = sorted((number for number in known if match_key(number) not in drawn_keys), key=_sort_key)
	named = len(known) - len(missing)
	lines = [
		f"Matched to BOM lines: {matched} of {len(callouts)} callouts ({named} of the BOM's {len(known)} numbers)."
	]
	unmatched = sorted((number for number in numbers if match_key(number) not in bom_keys), key=_sort_key)
	if unmatched:
		lines.append(
			"Not on the BOM (no line to match): " + ", ".join(f"{n} ({numbers[n]})" for n in unmatched) + "."
		)
	if missing:
		lines.append("On the BOM but with no callout: " + ", ".join(missing) + ".")
	return lines


def _sort_key(number: str) -> tuple:
	"""Numbers in order of their digits, so 51L is after 51 and before 52."""
	return tuple(int(re.match(r"\d*", part)[0] or 0) for part in number.split("-")), number
