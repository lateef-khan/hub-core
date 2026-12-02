# License: MIT
"""Finding the callouts of a drawing page, and the leader line that goes from each to its part.

A callout is the number printed beside a part. It comes from one of three places, and the vector data comes first:

1. The page's **text layer**, when the numbers are real text. The text is exact.
2. **Outlines**: a drawing program often turns each number into a filled black shape. The shape's box is exact
   (the position needs no guess), and its digits are read by OCR (`ocr.py`) as a suggestion.
3. **The page as a picture**, for numbers drawn with lines or a page that is a scan: the words OCR finds on it
   (`ocr.read_words`). Both the box and the number are OCR's.

Everything here is plain functions over `pdf_page.Page`, with no framework and no OCR program in them.
"""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import cache

UNREAD = "?"
FROM_TEXT = "Text layer"
FROM_OUTLINE = "Outlines and OCR"
FROM_PICTURE = "Page picture and OCR"

# What a drawing writes for the "-": a tilde ("11~3") and the dashes a word processor makes.
DASHES = str.maketrans({"~": "-", "–": "-", "—": "-", "−": "-", "﹣": "-", "－": "-"})
# A BOM number that is digits and one letter after them: the part's left and right ("51L", "51R").
SUFFIXED = re.compile(r"^\d{1,4}([A-Za-z])$")
# The letters a digit is often read as, tried only when a read is not a BOM number as it stands.
LOOKALIKES = str.maketrans(
	{"T": "7", "I": "1", "l": "1", "|": "1", "O": "0", "o": "0", "S": "5", "B": "8", "Z": "2"}
)

# A callout is as tall as the commonest small black shape. Letters and digits of other sizes are other text.
HEIGHT_BAND = (0.7, 1.4)
MIN_HEIGHT = 1.5
MAX_HEIGHT_OF_PAGE = 0.1
MAX_ASPECT = 8.0
# Digits of one number, drawn as separate shapes, are this close (a fraction of the height).
JOIN_GAP = 0.2
# A leader line starts this near the callout box (points), and reaches out at least this far.
LEADER_MARGIN = 4.0
LEADER_MIN_LENGTH = 3.0
# The share of a stroke width's lines that must start at a callout for the width to be the leader's.
LEADER_MIN_RATIO = 0.03
# When the leaders are as thick as the part lines, a part's long edge that passes a number is not a leader.
LEADER_MAX_LENGTH_SAME_WIDTH = 60.0
GRID = 16.0
# A callout needs at least this share of its box on the page to be one: a drawing may draw past the page's edge, and
# what is past the edge is not shown.
MIN_ON_PAGE = 0.5
# How sure OCR must be (0 to 100) of a word on the page picture: a BOM number is taken at less, as it is checked by
# the BOM; any other number only when OCR is sure, and a hatch or a screw thread read as digits is not.
MIN_CONFIDENCE_ON_BOM = 30.0
MIN_CONFIDENCE = 80.0


@dataclass
class Callout:
	"""One callout: its `box` (x, y, w, h in points from the page's top left), the `text` it names (`UNREAD` when
	nothing was read), what OCR read, where it came from, and the leader ends. `paths` are the outlines of its
	digits, kept only to read them."""

	box: tuple
	text: str = UNREAD
	ocr_text: str = ""
	source: str = FROM_OUTLINE
	anchors: list = field(default_factory=list)
	fixed: bool = False
	paths: list = field(default_factory=list)
	confidence: float = 0.0


@cache
def _patterns(letters: str) -> tuple:
	"""The callout number, and the number with a note beside it as one shape ("78(6PCS)": the number is what comes before
	the bracket). A number is digits, then one of `letters` when there are any, with the "-" of a range of parts: "95",
	"11-3", or "51L" with the letter L."""
	suffix = f"[{re.escape(letters)}]?" if letters else ""
	return (
		re.compile(rf"^\d{{1,4}}{suffix}(?:-\d{{1,3}})*$"),
		re.compile(rf"^(\d{{1,4}}{suffix}(?:[-~]\d{{1,3}})*)\s*\("),
	)


def suffixes(known) -> str:
	"""The letters that end a BOM number written as digits and one letter (the L and R of 51L and 51R), in order. A callout
	may end in one of them; a drawing whose BOM has none has callouts of digits only."""
	return "".join(sorted({match.group(1) for match in map(SUFFIXED.match, known) if match}))


def normalise(text: str) -> str:
	"""The text as the BOM writes a number: no spaces, and a dash where the drawing has a tilde."""
	return "".join(text.translate(DASHES).split())


def is_number(text: str, letters: str = "") -> bool:
	return bool(_patterns(letters)[0].match(text))


def number_of(text: str, letters: str = "") -> str:
	"""The callout number in a read, or "" when it holds none: the whole read, or the part before a bracket. A number may
	end in one of `letters` (`suffixes`)."""
	text = normalise(text)
	number, noted = _patterns(letters)
	if number.match(text):
		return text
	found = noted.match(text)
	return found.group(1) if found else ""


def fit_to_bom(text: str, known: set) -> str:
	"""A number on the BOM that `text` is a slip of, or "" when there is no single such number. A slip is a lookalike
	letter ("T7" for 77), one digit too many ("719" for 79), or a range of parts that lost its first digits ("1~21" or
	"~21" for 11-21: OCR drops the 1 of 11). The "-" of a range is never taken out: "1~21" is not 121. It is a
	suggestion: the callout keeps the raw read beside it."""
	text = normalise(text)
	if not text or text in known:
		return text if text in known else ""
	candidates = {text.translate(LOOKALIKES)}
	candidates |= {text[:index] + text[index + 1 :] for index in range(len(text)) if text[index] != "-"}
	if "-" in text:
		candidates |= {number for number in known if number.endswith(text) and number[: -len(text)].isdigit()}
	found = {candidate for candidate in candidates if candidate in known}
	return found.pop() if len(found) == 1 else ""


def on_page(page, callouts) -> list[Callout]:
	"""The callouts with at least `MIN_ON_PAGE` of their box on the page. The rest are drawn past the page's edge, where
	nobody sees them."""
	return [callout for callout in callouts if _share_on_page(page, callout.box) >= MIN_ON_PAGE]


def clip_to_page(page, callouts) -> None:
	"""Cut each callout's box (kept as it is when it lies on the page) to the page, so no box starts left of or above the
	page, which a hotspot row cannot hold, or ends past its right or bottom edge. Callouts must be `on_page`."""
	for callout in callouts:
		x, y, width, height = callout.box
		left, top = max(x, 0.0), max(y, 0.0)
		right, bottom = min(x + width, page.width), min(y + height, page.height)
		callout.box = (left, top, right - left, bottom - top)


def _share_on_page(page, box) -> float:
	x, y, width, height = box
	across = max(0.0, min(x + width, page.width) - max(x, 0.0))
	down = max(0.0, min(y + height, page.height) - max(y, 0.0))
	return across * down / (width * height) if width * height else 0.0


# --- Outlines -------------------------------------------------------------------------------------------------


def find_outline_callouts(page) -> list[Callout]:
	"""One callout for each group of small black filled shapes of the commonest height, in reading order."""
	shapes = [path for path in page.paths if _is_small_black_glyph(path, page)]
	reference = _reference_height(shapes)
	if not reference:
		return []
	low, high = HEIGHT_BAND[0] * reference, HEIGHT_BAND[1] * reference
	band = [path for path in shapes if low <= _height(path.box) <= high]
	groups = _join(band, JOIN_GAP * reference)
	callouts = []
	for group in groups:
		box = _union([path.box for path in group])
		width, height = box[2] - box[0], box[3] - box[1]
		if width > MAX_ASPECT * height:
			continue
		callouts.append(Callout(box=_xywh(box), paths=group))
	return sorted(callouts, key=lambda callout: (round(callout.box[1] / reference), callout.box[0]))


def _is_small_black_glyph(path, page) -> bool:
	if not path.is_glyph_like or sum(path.fill[:3]) > 3 * 90:
		return False
	height = _height(path.box)
	return MIN_HEIGHT <= height <= MAX_HEIGHT_OF_PAGE * page.height


def _height(box) -> float:
	return box[3] - box[1]


def _reference_height(shapes) -> float:
	"""The commonest height, found as the fullest 1 point window, and the middle height inside it."""
	heights = sorted(_height(path.box) for path in shapes)
	if not heights:
		return 0.0
	counts = Counter(round(height * 2) / 2 for height in heights)
	best = max(
		counts, key=lambda centre: counts[centre] + counts.get(centre - 0.5, 0) + counts.get(centre + 0.5, 0)
	)
	near = [height for height in heights if abs(height - best) <= 0.5]
	return near[len(near) // 2]


def _join(paths, gap) -> list[list]:
	"""The paths in groups: shapes side by side on one line are one callout (the digits of "11")."""
	order = sorted(paths, key=lambda path: path.box[0])
	parent = list(range(len(order)))

	def find(index):
		while parent[index] != index:
			parent[index] = parent[parent[index]]
			index = parent[index]
		return index

	for index, path in enumerate(order):
		for other in range(index + 1, len(order)):
			if order[other].box[0] - path.box[2] > gap + (path.box[2] - path.box[0]):
				break
			if _side_by_side(path.box, order[other].box, gap):
				parent[find(other)] = find(index)
	groups = defaultdict(list)
	for index, path in enumerate(order):
		groups[find(index)].append(path)
	return list(groups.values())


def _side_by_side(a, b, gap) -> bool:
	overlap = min(a[3], b[3]) - max(a[1], b[1])
	if overlap < 0.5 * min(_height(a), _height(b)):
		return False
	between = max(a[0], b[0]) - min(a[2], b[2])
	return between <= gap


# --- Text layer -----------------------------------------------------------------------------------------------


def find_text_callouts(page, letters: str = "") -> list[Callout]:
	"""Callouts read from the text layer. The characters are taken in the order the PDF writes them: the digits of one
	number are one string, each digit beside the one before it. A string can run across the page or down it, so a
	drawing drawn sideways reads as one drawn upright, turned or not. A number drawn twice in one place (a bold made by
	drawing the text twice) is one callout. Some PDFs write each digit as a string of its own: lone digits beside each
	other, the way the page's other numbers run, are one number. A number may end in one of `letters` (`suffixes`)."""
	runs, run, way = [], [], None
	for char in page.text_chars:
		if run and run[-1][5] == char[5] and _twin(run[-1], char):
			continue
		step = _beside(run[-1], char, way) if run and run[-1][5] == char[5] else None
		if run and step is None:
			runs.append(run)
			run, way = [], None
		elif run:
			way = step
		run.append(char)
	if run:
		runs.append(run)
	callouts = []
	for run in _join_lone_digits(runs):
		_close(run, callouts, letters)
	return _once(callouts)


# The digits of one number: in line (overlapping by this share of the smaller across), and this close along the line (a
# share of the taller glyph).
TEXT_IN_LINE = 0.5
TEXT_GAP = 0.6
# Two characters whose middles are closer than this (a share of the glyph) are the same character drawn twice.
SAME_GLYPH = 0.2
ACROSS, DOWN = 0, 1
# The margin round a number's ink, as a share of its digits' height.
TEXT_MARGIN = 0.2


def _beside(last, char, way=None):
	"""`ACROSS` or `DOWN` when `char` is the next character of a number after `last` that way (any way when `way` is
	None), else None. Boxes are (left, top, right, bottom) at indexes 1 to 4."""
	a, b = last[1:5], char[1:5]
	for along in (ACROSS, DOWN) if way is None else (way,):
		other = 1 - along
		small = min(a[2 + other] - a[other], b[2 + other] - b[other])
		glyph = max(a[2 + other] - a[other], b[2 + other] - b[other])
		in_line = min(a[2 + other], b[2 + other]) - max(a[other], b[other])
		if small <= 0 or in_line < TEXT_IN_LINE * small:
			continue
		gap = max(a[along], b[along]) - min(a[2 + along], b[2 + along])
		apart = abs((a[along] + a[2 + along]) - (b[along] + b[2 + along])) / 2
		if gap <= TEXT_GAP * glyph and apart >= SAME_GLYPH * glyph:
			return along
	return None


def _twin(last, char) -> bool:
	"""Whether `char` is `last` drawn a second time in the same place (the second may be a little larger)."""
	glyph = max(last[4] - last[2], char[4] - char[2], 1.0)
	middles = (abs(last[1] + last[3] - char[1] - char[3]) / 2, abs(last[2] + last[4] - char[2] - char[4]) / 2)
	return last[0] == char[0] and max(middles) < SAME_GLYPH * glyph


def _join_lone_digits(runs) -> list:
	"""The runs, with lone digits that are beside each other joined, in the PDF's order, the way most of the page's
	longer runs go (across when none do). A lone digit drawn twice in one place is kept once."""
	ways = Counter(_beside(run[0], run[1]) for run in runs if len(run) > 1)
	way = DOWN if ways[DOWN] > ways[ACROSS] else ACROSS
	lone = sorted(
		(index for index, run in enumerate(runs) if len(run) == 1 and run[0][0].isdigit()),
		key=lambda index: runs[index][0][1 + way],
	)
	parent = {index: index for index in lone}
	dropped = set()
	for position, index in enumerate(lone):
		if index not in dropped:
			_link_lone_digit(runs, index, lone[position + 1 :], way, parent, dropped)

	groups = defaultdict(list)
	for index in lone:
		if index not in dropped:
			groups[_root(parent, index)].append(index)

	joined = dict.fromkeys(dropped)
	for members in groups.values():
		members.sort()
		joined[members[0]] = [runs[member][0] for member in members]
		joined.update(dict.fromkeys(members[1:]))
	return [joined.get(index, run) for index, run in enumerate(runs) if joined.get(index, run) is not None]


def _link_lone_digit(runs, index, later, way, parent, dropped) -> None:
	"""Link the lone digit `index` with the `later` ones beside it (in `parent`), and drop (into `dropped`) each one
	that is the same digit drawn again in its place."""
	char = runs[index][0]
	height = char[4 - way] - char[2 - way]
	for other in later:
		if runs[other][0][1 + way] - char[3 + way] > TEXT_GAP * 2 * height:
			break
		if other in dropped:
			continue
		if _twin(char, runs[other][0]):
			dropped.add(other)
		elif _beside(char, runs[other][0], way) is not None:
			parent[_root(parent, other)] = _root(parent, index)


def _root(parent, index):
	"""The first digit of the group `index` is in, shortening the path to it on the way."""
	while parent[index] != index:
		parent[index] = parent[parent[index]]
		index = parent[index]
	return index


def _once(callouts) -> list[Callout]:
	"""The callouts, with a number drawn twice in one place kept once."""
	kept = []
	for callout in callouts:
		if not any(other.text == callout.text and _same_box(other.box, callout.box) for other in kept):
			kept.append(callout)
	return kept


def _same_box(a, b) -> bool:
	return all(abs(p - q) <= 0.2 * max(a[3], b[3], 1.0) for p, q in zip(a, b, strict=True))


def _close(run, callouts, letters="") -> None:
	if not run:
		return
	text = normalise("".join(char[0] for char in run))
	if not is_number(text, letters):
		return
	left, top, right, bottom = _union([char[1:5] for char in run])
	# The ink with a margin, about the box a font gives its line: a hotspot as big as the number looks.
	margin = TEXT_MARGIN * max(max(char[3] - char[1], char[4] - char[2]) for char in run)
	box = (left - margin, top - margin, right + margin, bottom + margin)
	callouts.append(Callout(box=_xywh(box), text=text, source=FROM_TEXT))


# --- The page as a picture ----------------------------------------------------------------------------------


def find_word_callouts(words, scale: float, known) -> list[Callout]:
	"""Callouts from the words OCR found on a picture of the page drawn at `scale` pixels for each point: each word
	that is a callout number, the BOM's numbers (`known`) at a lower confidence than others. A number may end in a letter
	that ends a BOM number (`suffixes`)."""
	letters = suffixes(known)
	callouts = []
	for word in words:
		number = number_of(word.text, letters)
		if not number:
			continue
		floor = MIN_CONFIDENCE_ON_BOM if number in known else MIN_CONFIDENCE
		if word.confidence < floor:
			continue
		box = tuple(value / scale for value in word.box)
		callouts.append(
			Callout(box=box, text=number, ocr_text=word.text, source=FROM_PICTURE, confidence=word.confidence)
		)
	return callouts


# --- Leader lines ---------------------------------------------------------------------------------------------


def attach_leaders(page, callouts) -> float | None:
	"""Fill `anchors` of each callout: the far ends of the lines that start at its box. Returns the stroke width
	that was taken to be the leader lines' (a drawing draws them thinner than the part lines), or None when no
	width starts at the callouts often enough."""
	if not callouts:
		return None

	touches, totals = _leader_touches(page, callouts)
	width = _leader_width(touches, totals, len(callouts))
	if width is None:
		return None

	# Leaders as thick as the part lines: only a short line from a callout is a leader.
	same_width = width == totals.most_common(1)[0][0]
	for index, found in touches[width].items():
		ends = [end for end, length in found if not same_width or length <= LEADER_MAX_LENGTH_SAME_WIDTH]
		callouts[index].anchors = _distinct(ends)
	return width


def _leader_touches(page, callouts):
	"""For each stroke width, the far end and length of each of its lines that starts at a callout's box, by callout;
	and how many lines of each width the page has."""
	grid = _grid([_near(callout.box) for callout in callouts])
	touches = defaultdict(lambda: defaultdict(list))
	totals = Counter()
	for path in page.paths:
		if path.fill is not None or path.stroke is None:
			continue
		width = round(path.width, 2)
		for start, end in _lines(path):
			totals[width] += 1
			length = math.dist(start, end)
			if length >= LEADER_MIN_LENGTH:
				for index, far in _leader_ends(grid, callouts, start, end):
					touches[width][index].append((far, length))
	return touches, totals


def _leader_ends(grid, callouts, start, end):
	"""Each callout the line from `start` to `end` starts at, with the line's far end from it."""
	for near, far in ((start, end), (end, start)):
		for index in _boxes_at(grid, callouts, near):
			if not _inside(_near(callouts[index].box), far):
				yield index, far


def _leader_width(touches, totals, callout_count):
	"""The stroke width of the leader lines. A drawing usually draws them thinner than the part lines, so the width
	whose lines most often start at a callout, as a share of all its lines, is the leader's. When no width stands out
	(the leaders are as thick as the part lines) it is the width that reaches most callouts, if it reaches at least half
	of them."""
	best, best_ratio = None, 0.0
	for width, found in touches.items():
		ratio = sum(len(ends) for ends in found.values()) / totals[width]
		if len(found) >= max(3, callout_count // 20) and ratio >= LEADER_MIN_RATIO and ratio > best_ratio:
			best, best_ratio = width, ratio
	if best is None and touches:
		widest = max(touches, key=lambda width: len(touches[width]))
		if len(touches[widest]) * 2 >= callout_count:
			best = widest
	return best


def _lines(path):
	"""The straight lines of a stroked path, as pairs of points."""
	for subpath in path.subpaths:
		last = None
		for command in subpath:
			if command[0] == "M":
				last = command[1:3]
			elif command[0] == "L":
				if last is not None:
					yield last, command[1:3]
				last = command[1:3]
			elif command[0] == "C":
				last = command[5:7]


def _near(box):
	"""The box (x, y, w, h) with the margin, as left, top, right, bottom."""
	x, y, w, h = box
	return (x - LEADER_MARGIN, y - LEADER_MARGIN, x + w + LEADER_MARGIN, y + h + LEADER_MARGIN)


def _inside(box, point) -> bool:
	return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def _grid(boxes) -> dict:
	"""A map from a grid cell to the boxes that reach it, so a point finds the boxes near it at once."""
	cells = defaultdict(list)
	for index, box in enumerate(boxes):
		for column in range(int(box[0] // GRID), int(box[2] // GRID) + 1):
			for row in range(int(box[1] // GRID), int(box[3] // GRID) + 1):
				cells[(column, row)].append(index)
	return cells


def _boxes_at(grid, callouts, point):
	for index in grid.get((int(point[0] // GRID), int(point[1] // GRID)), ()):
		if _inside(_near(callouts[index].box), point):
			yield index


def _distinct(points) -> list:
	seen, result = set(), []
	for x, y in points:
		key = (round(x, 1), round(y, 1))
		if key not in seen:
			seen.add(key)
			result.append([key[0], key[1]])
	return result


def _union(boxes) -> tuple:
	return (
		min(box[0] for box in boxes),
		min(box[1] for box in boxes),
		max(box[2] for box in boxes),
		max(box[3] for box in boxes),
	)


def _xywh(box) -> tuple:
	return (box[0], box[1], box[2] - box[0], box[3] - box[1])
