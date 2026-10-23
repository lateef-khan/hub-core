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

// The shop's drawing page opens the importer's pictures (no PDF). A stand-in canvas records what is drawn on it, and a
// stand-in picture "loads" as soon as it is given a URL: 1200 by 800 pixels, two pixels a point of a 600 by 400 page.
function pictureStage() {
	const canvases = [];
	const context = (canvas) => ({
		fillRect() {},
		setTransform(...matrix) {
			canvas.transform = matrix;
		},
		drawImage(...args) {
			canvas.drawn.push(args);
		},
	});
	vi.stubGlobal("document", {
		createElement() {
			const canvas = { width: 0, height: 0, drawn: [], transform: [1, 0, 0, 1, 0, 0] };
			canvas.getContext = () => context(canvas);
			canvases.push(canvas);
			return canvas;
		},
	});
	vi.stubGlobal(
		"Image",
		class {
			naturalWidth = 1200;
			naturalHeight = 800;
			set src(url) {
				this.url = url;
				queueMicrotask(() => this.onload());
			}
		}
	);
	return canvases;
}

// Where the canvas puts the picture's pixel (px, py): its transform applied to the point.
function placed(canvas, px, py) {
	const [a, b, c, d, e, f] = canvas.transform;
	return [a * px + c * py + e, b * px + d * py + f];
}

describe("openDrawing with the importer's pictures", () => {
	const view = (turn) => ({ drawing: "", drawing_png: "/x.png", page_width: 600, page_height: 400, turn });

	it("stands the page as it is when it has no turn", async () => {
		pictureStage();
		const { openDrawing } = await import("../drawing.js");
		const opened = await openDrawing(view(0));
		expect(opened.shown).toEqual({ width: 600, height: 400 });
		expect([opened.motion.width, opened.motion.height]).toEqual([1200, 800]);
		expect(placed(opened.motion, 0, 0)).toEqual([0, 0]);
		vi.unstubAllGlobals();
	});

	// Turned 90 degrees clockwise: the page's top-left corner goes to the top-right of the upright picture, and its
	// bottom-left corner to the top-left.
	it("turns the motion picture upright for a quarter turn", async () => {
		pictureStage();
		const { openDrawing } = await import("../drawing.js");
		const opened = await openDrawing(view(90));
		expect(opened.shown).toEqual({ width: 400, height: 600 });
		expect([opened.motion.width, opened.motion.height]).toEqual([800, 1200]);
		expect(placed(opened.motion, 0, 0)).toEqual([800, 0]);
		expect(placed(opened.motion, 0, 800)).toEqual([0, 0]);
		vi.unstubAllGlobals();
	});

	// The region is in the upright page: its top-left 100 by 50 points is the page's bottom-left 50 by 100 points.
	it("sharpens a region of the upright page from the matching part of the picture", async () => {
		pictureStage();
		const { openDrawing } = await import("../drawing.js");
		const opened = await openDrawing(view(90));
		const { promise } = opened.sharpen({ x0: 0, y0: 0, x1: 100, y1: 50 }, 1);
		const sharp = await promise;
		expect(sharp).toMatchObject({ x: 0, y: 0, width: 100, height: 50 });
		expect([sharp.canvas.width, sharp.canvas.height]).toEqual([100, 50]);
		const [, sx, sy, sw, sh, dx, dy, dw, dh] = sharp.canvas.drawn[0];
		expect([sx, sy, sw, sh]).toEqual([0, 600, 100, 200]);
		// The crop's corners land on the canvas's corners: page (0, 400) at the top-left, page (50, 300) at the bottom-right.
		expect(placed(sharp.canvas, dx, dy + dh)).toEqual([0, 0]);
		expect(placed(sharp.canvas, dx + dw, dy)).toEqual([100, 50]);
		vi.unstubAllGlobals();
	});
});
