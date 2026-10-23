import { describe, expect, it, vi } from "vitest";

vi.mock("pdfjs-dist/build/pdf.mjs", () => ({}));
vi.mock("pdfjs-dist/build/pdf.worker.mjs", () => ({}));

const { viewportScale } = await import("../drawing.js");

describe("viewportScale", () => {
	it("is the pixels per point when the record's page is the PDF's", () => {
		expect(viewportScale(3, 612, 612)).toBe(3);
	});

	// A record typed as 1224 points wide over a 612-point PDF: one PDF point is two record points, so 3 pixels per
	// record point is 6 pixels per PDF point.
	it("grows a PDF page that is smaller than the record says", () => {
		expect(viewportScale(3, 1224, 612)).toBe(6);
	});

	it("shrinks a PDF page that is larger than the record says", () => {
		expect(viewportScale(3, 612, 1224)).toBe(1.5);
	});
});

const { drawingSource, sourceRect } = await import("../drawing.js");

describe("drawingSource", () => {
	it("draws the PDF when the view names it (Desk)", () => {
		expect(drawingSource({ drawing: "/private/files/gt85.pdf", drawing_png: "/x.png" })).toBe("pdf");
	});

	it("draws the importer's pictures when the view names no PDF (the shop)", () => {
		expect(drawingSource({ drawing: "", drawing_png: "/x.png", drawing_svg: "/x.svg" })).toBe("pictures");
	});

	it("has nothing to draw with neither", () => {
		expect(drawingSource({ drawing: "" })).toBe("");
	});
});

describe("sourceRect", () => {
	// The motion PNG of an A3 page (1191 by 842 points) is 3600 pixels wide: about 3.02 pixels a point.
	it("turns a region in points into the PNG's pixels", () => {
		const rect = sourceRect({ x0: 100, y0: 50, x1: 200, y1: 150 }, 1191, 842, 3600, 2545);
		expect(rect.sx).toBeCloseTo(302.27, 1);
		expect(rect.sw).toBeCloseTo(302.27, 1);
		expect(rect.sy).toBeCloseTo(151.13, 1);
		expect(rect.sh).toBeCloseTo(302.26, 1);
	});

	it("is the region itself for the SVG, which is in the page's points", () => {
		expect(sourceRect({ x0: 10, y0: 20, x1: 40, y1: 60 }, 600, 400, 600, 400)).toEqual({ sx: 10, sy: 20, sw: 30, sh: 40 });
	});
});
