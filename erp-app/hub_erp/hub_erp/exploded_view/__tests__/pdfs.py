# License: MIT
"""Small PDFs written by hand for the importer's tests, so the answers are the numbers written here."""

# A page of 200 by 100 points. The PDF's own origin is the bottom left; the importer's is the top left.
# Four callouts are black filled boxes 6 points tall and 6 to 9 wide (a drawing program's digits; no two have the same
# outline, as no two different numbers do). Three have a thin leader line (0.24 wide) that starts at the box. The
# fourth has none. A thick frame (0.72 wide) is drawn
# nearby and does not touch a box. A box twice as tall is a title and is not a callout.
# A page may also write text in Helvetica, the font `/F1`, or in `/F2`: Helvetica whose font box is 6 times as tall
# as its letters, as some drawing programs' fonts are.
CALLOUTS = """
20 70 6 6 re f
20 50 7 6 re f
20 30 8 6 re f
20 10 9 6 re f
100 70 12 12 re f
0.24 w
26 73 m 50 73 l S
27 53 m 50 63 l S
28 33 m 50 23 l S
0.72 w
60 10 100 40 re S
"""


def make_pdf(content: str = CALLOUTS, width: int = 200, height: int = 100, rotate: int = 0) -> bytes:
	"""A one-page PDF whose page content is the stream `content`."""
	stream = content.strip().encode("ascii")
	objects = [
		b"<< /Type /Catalog /Pages 2 0 R >>",
		b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
		f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Rotate {rotate} /Contents 4 0 R "
		"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> "
		"/F2 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /FontDescriptor << /Type /FontDescriptor "
		"/FontName /Helvetica /Flags 32 /FontBBox [-166 -2000 1000 4000] /ItalicAngle 0 /Ascent 4000 /Descent -2000 "
		"/CapHeight 718 /StemV 88 >> >> >> >> >>".encode(),
		b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
	]
	out = bytearray(b"%PDF-1.4\n")
	offsets = []
	for number, body in enumerate(objects, start=1):
		offsets.append(len(out))
		out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
	xref = len(out)
	out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
	for offset in offsets:
		out += b"%010d 00000 n \n" % offset
	out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
	return bytes(out)
