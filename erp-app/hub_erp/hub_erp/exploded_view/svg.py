# License: MIT
"""The drawing as one compact SVG for a web page.

A drawing PDF holds tens of thousands of small paths (the GT85 one has 54,864). Written one element each, they make a
12 MB file that a browser is slow to draw. Paths with the same look are joined into one element, and the
coordinates are rounded to a tenth of a point. The same drawing is then 3 MB in five elements.

The SVG is in the page's space, 1 unit for 1 PDF point with the origin at the top left, so the hotspot boxes, which
are in the same points, fit on it with no scaling. It holds only the page's vector paths: text and pictures on the
page are left out, and the import report says how many (`pdf_page.Page`). A page with too many paths for one file, or
with no drawn lines at all (an image-only PDF, a scan), is written as one picture instead (`picture`).
"""

import base64
from collections import defaultdict
from xml.sax.saxutils import quoteattr

PRECISION = 1
CAPS = ("butt", "round", "square")
JOINS = ("miter", "round", "bevel")
# A white shape this much of the page is the paper, and the SVG draws its own.
PAPER_SHARE = 0.9
# The most bytes a drawing's SVG may have: the framework's default limit for a file (10 MB), which a site may change.
MAX_BYTES = 10 * 1024 * 1024


def build(page) -> str:
	"""The SVG text of `page` (a `pdf_page.Page`)."""
	size = f'viewBox="0 0 {_n(page.width)} {_n(page.height)}" width="{_n(page.width)}" height="{_n(page.height)}"'
	out = [
		f'<svg xmlns="http://www.w3.org/2000/svg" {size}>',
		'<rect width="100%" height="100%" fill="#fff"/>',
	]
	run = defaultdict(list)
	for path in page.paths:
		if _is_paper(path, page):
			continue
		if _hides(path):
			# A white shape covers what was painted before it, so what came before is written first, in order.
			_flush(run, out)
			out.append(_element(_style(path), _data(path)))
			continue
		run[_style(path)].append(_data(path))
	_flush(run, out)
	out.append("</svg>")
	return "".join(out)


def picture(page, png: bytes) -> str:
	"""The page as one picture (`png`, the page drawn) in an SVG of the same size and space as `build`'s. For a page with
	no drawn lines (a scan), and for a page whose lines are too many to write: a scanned drawing traced to a million tiny
	squares, one for each pixel of the scan, makes an SVG of tens of megabytes. Its lines are a picture already."""
	data = base64.b64encode(png).decode()
	return (
		f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(page.width)} {_n(page.height)}" '
		f'width="{_n(page.width)}" height="{_n(page.height)}">'
		f'<image width="{_n(page.width)}" height="{_n(page.height)}" preserveAspectRatio="none" '
		f'href="data:image/png;base64,{data}"/></svg>'
	)


def _is_paper(path, page) -> bool:
	if path.fill is None or path.stroke is not None and path.width > 0 or not _is_white(path.fill):
		return False
	width, height = path.box[2] - path.box[0], path.box[3] - path.box[1]
	return width * height >= PAPER_SHARE * page.width * page.height


def _hides(path) -> bool:
	return path.fill is not None and _is_white(path.fill)


def _is_white(colour) -> bool:
	return colour[0] > 250 and colour[1] > 250 and colour[2] > 250 and colour[3] > 250


def _flush(run, out) -> None:
	"""Write the waiting paths: the fills first, then the lines on top of them."""
	for style in sorted(run, key=lambda style: style[0] is None):
		out.append(_element(style, "".join(run[style])))
	run.clear()


def _style(path) -> tuple:
	stroked = path.stroke is not None and path.width > 0
	return (
		_rgb(path.fill) if path.fill else None,
		_opacity(path.fill),
		_rgb(path.stroke) if stroked else None,
		_opacity(path.stroke) if stroked else 1,
		round(path.width, 2) if stroked else 0,
		tuple(round(value, 2) for value in path.dash) if stroked else (),
		path.cap,
		path.join,
		path.even_odd,
	)


def _element(style, data) -> str:
	fill, fill_opacity, stroke, stroke_opacity, width, dash, cap, join, even_odd = style
	attributes = [f'fill="{fill}"' if fill else 'fill="none"']
	if fill:
		attributes.append('class="glyph"' if not stroke else 'class="shape"')
		if fill_opacity != 1:
			attributes.append(f'fill-opacity="{fill_opacity}"')
		if even_odd:
			attributes.append('fill-rule="evenodd"')
	if stroke:
		attributes.append(f'stroke="{stroke}" stroke-width="{width:g}"')
		attributes.append(f'stroke-linecap="{CAPS[cap % 3]}" stroke-linejoin="{JOINS[join % 3]}"')
		if stroke_opacity != 1:
			attributes.append(f'stroke-opacity="{stroke_opacity}"')
		if dash:
			attributes.append(f"stroke-dasharray={quoteattr(' '.join(f'{value:g}' for value in dash))}")
	return f"<path {' '.join(attributes)} d={quoteattr(data)}/>"


def _data(path) -> str:
	parts = []
	for subpath in path.subpaths:
		for command in subpath:
			kind = command[0]
			if kind == "Z":
				parts.append("Z")
			else:
				parts.append(kind + " ".join(_n(value) for value in command[1:]))
	return "".join(parts)


def _rgb(colour) -> str:
	return "#{:02x}{:02x}{:02x}".format(*colour[:3])


def _opacity(colour) -> float:
	return round(colour[3] / 255, 2) if colour else 1


def _n(value: float) -> str:
	"""A number with one decimal at most, with no trailing zero: 12.0 is `12`."""
	text = f"{value:.{PRECISION}f}"
	return text.rstrip("0").rstrip(".") if "." in text else text
