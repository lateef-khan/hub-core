# License: MIT
"""The page as a picture, for two uses.

The **motion PNG** is shown while the viewer's camera moves: a browser that has to redraw a 3 MB SVG at every frame
stalls, but it can scale a PNG at 60 frames a second. The sharp SVG comes back when the camera stops. It is grey, not
colour, and its long side is `MOTION_LONG_SIDE` pixels (the GT85 drawing: 3572 by 2526 pixels, 584 KB).

The other picture is the page at a fixed resolution for OCR, when the page is a scan.
"""

import io

import pypdfium2 as pdfium
from PIL import Image

MOTION_LONG_SIDE = 3600
MOTION_MAX_SCALE = 4.0


def motion_png(source: bytes, width: float, height: float, index: int = 0) -> tuple[bytes, int, int]:
	"""The PNG file's bytes, and its width and height in pixels, for the page of `width` by `height` points."""
	scale = min(MOTION_MAX_SCALE, MOTION_LONG_SIDE / max(width, height))
	image = render(source, scale, index).convert("L")
	buffer = io.BytesIO()
	image.save(buffer, format="PNG", optimize=True)
	return buffer.getvalue(), image.width, image.height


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
