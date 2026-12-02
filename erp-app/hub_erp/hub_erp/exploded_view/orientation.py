# License: MIT
"""Which way up the drawing is on its page, and the way back from the drawing turned upright to the page.

Many A4 drawings are drawn sideways: the page is portrait, the picture is landscape, and every number reads from
bottom to top (or top to bottom). Read that way, the callouts' digits are on their side: the import found no or few
of them, and OCR read the ones it found as other numbers. So the page is read with OCR at each quarter turn, and the
turn whose read names the most of the BOM's numbers is the drawing's way up. The callouts are found on the page
turned that way, and their boxes and leader ends are turned back: a hotspot is always in the page's own space, as the
viewer draws the PDF as it lies on the page; the viewer turns it upright by the same turn (`view.turn`).

A turn is in degrees clockwise, as a PDF's /Rotate is. Plain functions, with no framework in them.
"""

from collections.abc import Callable

# The turns that are tried. Upside down (180) is left out: no drawing was found drawn that way, and a "6" upside down
# is a "9", so OCR can not tell it.
TURNS = (0, 90, 270)
# A turn is taken only when its read names this many more numbers than the page as it is, and this many times as many.
# A drawing the right way up is never turned by a few lucky reads of digits on their side.
MIN_GAIN = 5
MIN_RATIO = 1.5
# The turns a person may choose on the form: upside down too, for a drawing the vote can not tell.
CHOICES = (0, 90, 180, 270)


def by_hand(value) -> int | None:
	"""The turn a person chose (the form's Select gives text, and empty when none), or None when they chose none."""
	if value in (None, ""):
		return None
	turn = int(value)
	return turn if turn in CHOICES else None


def effective(chosen, found) -> int:
	"""The turn the viewer draws the page at: the one a person chose, else the one the import `found` (0 when it found none)."""
	turn = by_hand(chosen)
	return turn if turn is not None else (by_hand(found) or 0)


def choose(scores: dict) -> int:
	"""The turn to read the drawing at, from the `scores` of each turn (how many BOM numbers OCR found at it)."""
	if not scores:
		return 0
	upright = scores.get(0, 0)
	best = max(scores, key=lambda turn: (scores[turn], turn == 0))
	if best and scores[best] >= upright + MIN_GAIN and scores[best] >= MIN_RATIO * upright:
		return best
	return 0


def back(turn: int, width: float, height: float) -> Callable:
	"""A function from a point of the page turned by `turn` to the same point on the page as it is, `width` by `height`
	points."""
	if turn == 90:
		return lambda x, y: (y, height - x)
	if turn == 180:
		return lambda x, y: (width - x, height - y)
	if turn == 270:
		return lambda x, y: (width - y, x)
	return lambda x, y: (x, y)


def box_back(turn: int, width: float, height: float, box: tuple) -> tuple:
	"""The box (x, y, w, h) of the page turned by `turn` as a box of the page as it is."""
	point = back(turn, width, height)
	(x0, y0), (x1, y1) = point(box[0], box[1]), point(box[0] + box[2], box[1] + box[3])
	return (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
