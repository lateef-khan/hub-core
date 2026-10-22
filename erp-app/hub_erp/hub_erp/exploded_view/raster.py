# License: MIT
"""The page as a picture.

The **page picture** (`page_picture`) is what OCR reads when the numbers are not shapes of their own: grey, at
`ocr.PAGE_DPI`, and turned a quarter at a time to find which way up the drawing is.

The **motion PNG** is shown while the viewer's camera moves: a browser that has to redraw a 3 MB SVG at every frame
stalls, but it can scale a PNG at 60 frames a second. The sharp SVG comes back when the camera stops. It is grey, not
colour, and its long side is `MOTION_LONG_SIDE` pixels (the GT85 drawing: 3572 by 2526 pixels, 584 KB).
"""

import io

import pypdfium2 as pdfium
from PIL import Image

# A turn clockwise as Pillow does it: its ROTATE_90 turns a quarter anticlockwise.
_TRANSPOSE = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}

MOTION_LONG_SIDE = 3600
# The most pixels of a page picture for OCR: an A3 page at 400 dpi is 31 million.
MAX_PICTURE_PIXELS = 40_000_000
MOTION_MAX_SCALE = 4.0


def motion_png(source: bytes, width: float, height: float, index: int = 0) -> tuple[bytes, int, int]:
	"""The PNG file's bytes, and its width and height in pixels, for the page of `width` by `height` points."""
	scale = min(MOTION_MAX_SCALE, MOTION_LONG_SIDE / max(width, height))
	image = render(source, scale, index).convert("L")
	buffer = io.BytesIO()
	image.save(buffer, format="PNG", optimize=True)
	return buffer.getvalue(), image.width, image.height


def page_picture(source: bytes, dpi: int, index: int = 0) -> Image.Image:
	"""The page drawn grey on white at `dpi`, as it is shown, and drawn grey from the start: one byte a pixel, so an A3
	page at 400 dpi is 31 MB. A page so large that the picture would pass `MAX_PICTURE_PIXELS` is drawn smaller."""
	pdf = pdfium.PdfDocument(source)
	try:
		page = pdf[index]
		try:
			width, height = page.get_size()
			scale = min(dpi / 72, (MAX_PICTURE_PIXELS / (width * height)) ** 0.5)
			return (
				page.render(scale=scale, grayscale=True, may_draw_forms=False, draw_annots=False)
				.to_pil()
				.copy()
			)
		finally:
			page.close()
	finally:
		pdf.close()


def turned(image: Image.Image, turn: int) -> Image.Image:
	"""The picture turned `turn` degrees clockwise."""
	return image.transpose(_TRANSPOSE[turn]) if turn else image


def render(source: bytes, scale: float, index: int = 0) -> Image.Image:
	"""The page drawn on white, `scale` pixels for each point. Annotations (a stamp, a note) are not drawn: the SVG has
	none, and the picture must look like it, or the stamp would show while the camera moves and vanish when it stops."""
	pdf = pdfium.PdfDocument(source)
	try:
		page = pdf[index]
		try:
			return page.render(scale=scale, may_draw_forms=False, draw_annots=False).to_pil().convert("RGB")
		finally:
			page.close()
	finally:
		pdf.close()
