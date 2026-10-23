// License: MIT
// Where the viewer gets its drawing from. This is the only file that knows the drawing is a PDF: `openDrawing` is the one
// function to change when a view also carries a ready-made image of the drawing (the importer's SVG or PNG). Everything
// else asks the object it returns.
//
// pdf.js (Apache-2.0) draws the PDF on a canvas, in the browser, from the file on the Exploded View record. The viewer
// shows two pictures of it: `motion`, the whole page drawn once, which the browser only has to scale while the camera
// moves, and `sharpen(region, pxPerPt)`, the part the stage shows drawn at the size it is shown, for when the camera is
// still. The page is drawn on the main thread's "fake worker" that pdf.worker.mjs provides, so the bundle needs no
// second file; pdf.js still draws in small slices, so the page stays responsive.
import * as pdfjs from "pdfjs-dist/build/pdf.mjs";
import "pdfjs-dist/build/pdf.worker.mjs";
import { normalizeTurn, pdfRotation, turnedPage } from "./turn.js";

// Pixels per point of the motion picture, and the most pixels one side of any canvas may have (browsers refuse more).
export const MOTION_PX_PER_PT = 3;
export const MAX_SIDE = 4096;

/** The pixels per point to draw `size` points on a canvas of at most `MAX_SIDE` pixels, wanting `wanted` pixels per point. */
export function pixelsPerPoint(wanted, width, height) {
	return Math.min(wanted, MAX_SIDE / Math.max(width, height));
}

/** The pdf.js viewport scale that draws a PDF page `pdfWidth` points wide at `pxPerPt` pixels per point of the record's
 * page, `recordWidth` points wide. */
export function viewportScale(pxPerPt, recordWidth, pdfWidth) {
	return (pxPerPt * recordWidth) / pdfWidth;
}

function canvasOf(width, height) {
	const canvas = document.createElement("canvas");
	canvas.width = Math.max(1, Math.ceil(width));
	canvas.height = Math.max(1, Math.ceil(height));
	return canvas;
}

/**
 * Opens the drawing of `view` (a `get_view` answer), drawn upright: turned by the view's `turn` (degrees clockwise). Resolves to
 * `{width, height, shown, motion, sharpen, destroy}`:
 * - `width`, `height`: the page in points, the space the hotspots are in (the record's, else the PDF's own), not turned;
 * - `shown`: `{width, height}`, the page turned, which the pictures below are in (swapped for a quarter turn);
 * - `motion`: a canvas of the whole page turned, `shown.width` by `shown.height` points when scaled to the page;
 * - `sharpen(region, pxPerPt)`: `{promise, cancel}`; the promise gives `{canvas, x, y, width, height}`, a canvas of
 *   `region` ({x0, y0, x1, y1} in points of the page turned) that goes at (x, y) points, or rejects when cancelled;
 * - `destroy()`: frees the PDF.
 */
export async function openDrawing(view) {
	if (!view.drawing) throw new Error("This Exploded View has no drawing.");
	const task = pdfjs.getDocument({ url: view.drawing, isEvalSupported: false });
	const doc = await task.promise;
	const page = await doc.getPage(1);
	const turn = normalizeTurn(view.turn);
	const rotation = pdfRotation(page.rotate, turn);
	const own = page.getViewport({ scale: 1 });
	const width = view.page_width || own.width;
	const height = view.page_height || own.height;
	const shown = turnedPage(turn, { width, height });
	const ownShown = page.getViewport({ scale: 1, rotation });

	function draw(canvas, pxPerPt, x0, y0) {
		const viewport = page.getViewport({
			scale: viewportScale(pxPerPt, shown.width, ownShown.width),
			rotation,
			offsetX: -x0 * pxPerPt,
			offsetY: -y0 * pxPerPt,
		});
		return page.render({ canvas, viewport, background: "white" });
	}

	const motionScale = pixelsPerPoint(MOTION_PX_PER_PT, shown.width, shown.height);
	const motion = canvasOf(shown.width * motionScale, shown.height * motionScale);
	const motionTask = draw(motion, motionScale, 0, 0);

	return {
		width,
		height,
		shown,
		motion,
		ready: motionTask.promise,
		sharpen(region, pxPerPt) {
			const x0 = Math.max(0, region.x0);
			const y0 = Math.max(0, region.y0);
			const x1 = Math.min(shown.width, region.x1);
			const y1 = Math.min(shown.height, region.y1);
			const scale = pixelsPerPoint(pxPerPt, x1 - x0, y1 - y0);
			const canvas = canvasOf((x1 - x0) * scale, (y1 - y0) * scale);
			const rendering = draw(canvas, scale, x0, y0);
			return {
				promise: rendering.promise.then(() => ({ canvas, x: x0, y: y0, width: x1 - x0, height: y1 - y0 })),
				cancel: () => rendering.cancel(),
			};
		},
		destroy() {
			motionTask.cancel();
			return doc.destroy();
		},
	};
}
