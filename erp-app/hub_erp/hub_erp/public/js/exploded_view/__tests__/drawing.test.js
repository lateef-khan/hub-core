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
