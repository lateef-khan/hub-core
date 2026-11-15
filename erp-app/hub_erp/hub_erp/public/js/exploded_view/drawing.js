// License: MIT
// Where the viewer gets its drawing from. This is the only file that knows what the drawing is: the source PDF (Desk), or
// the importer's pictures of it, the motion PNG and the SVG (the shop, which never sends the PDF to a browser; see
// `drawingSource`). Everything else asks the object `openDrawing` returns.
//
// pdf.js (Apache-2.0) draws the PDF on a canvas, in the browser, from the file on the Exploded View record. The viewer
// shows two pictures of it: `motion`, the whole page drawn once, which the browser only has to scale while the camera
// moves, and `sharpen(region, pxPerPt)`, the part the stage shows drawn at the size it is shown, for when the camera is
// still. The page is drawn on the main thread's "fake worker" that pdf.worker.mjs provides, so the bundle needs no
// second file; pdf.js still draws in small slices, so the page stays responsive.
import * as pdfjs from "pdfjs-dist/build/pdf.mjs";
import "pdfjs-dist/build/pdf.worker.mjs";
import { normalizeTurn, pdfRotation, toPaper, turnedPage } from "./turn.js";

// Pixels per point of the motion picture, and the most pixels one side of any canvas may have (browsers refuse more).
export const MOTION_PX_PER_PT = 3;
export const MAX_SIDE = 4096;

/** The pixels per point to draw `size` points on a canvas of at most `MAX_SIDE` pixels, wanting `wanted` pixels per point. */
export function pixelsPerPoint(wanted, width, height) {
	return Math.min(wanted, MAX_SIDE / Math.max(width, height));
}

/** "pdf" when the view names its source PDF (`drawing`), "pictures" when it names only the importer's motion PNG
 * (`drawing_png`, and the SVG `drawing_svg` for the sharp picture), or "" when it names neither. */
export function drawingSource(view) {
	if (view.drawing) return "pdf";
	return view.drawing_png ? "pictures" : "";
}

/** The rectangle of a picture `imageWidth` by `imageHeight` pixels, drawn over the whole page of `width` by `height`
 * points, that shows the page's `region` ({x0, y0, x1, y1} in points): `{sx, sy, sw, sh}` in the picture's pixels. */
export function sourceRect(region, width, height, imageWidth, imageHeight) {
	const kx = imageWidth / width;
	const ky = imageHeight / height;
	return { sx: region.x0 * kx, sy: region.y0 * ky, sw: (region.x1 - region.x0) * kx, sh: (region.y1 - region.y0) * ky };
}

/** The canvas transform `[a, b, c, d, e, f]` that draws a point of the page (`paper`, `{width, height}`) on a canvas of
 * the page turned by `turn`, whose top-left is the turned page's point (`x0`, `y0`), at `scale` pixels per point. */
export function turnedCanvasTransform(turn, paper, x0, y0, scale) {
	const { width, height } = paper;
	const [a, b, c, d, e, f] = turnedAxes(turn, width, height);
	return [a * scale, b * scale, c * scale, d * scale, (e - x0) * scale, (f - y0) * scale];
}

function turnedAxes(turn, width, height) {
	if (turn === 90) return [0, 1, -1, 0, height, 0];
	if (turn === 180) return [-1, 0, 0, -1, width, height];
	if (turn === 270) return [0, -1, 1, 0, 0, width];
	return [1, 0, 0, 1, 0, 0];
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
	const source = drawingSource(view);
	if (source === "pictures") return openPictures(view);
	if (!source) throw new Error("This Exploded View has no drawing.");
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

function loadImage(url) {
	return new Promise((resolve, reject) => {
		const image = new Image();
		image.decoding = "async";
		image.onload = () => resolve(image);
		image.onerror = () => reject(new Error(`The picture ${url} could not be loaded.`));
		image.src = url;
	});
}

// The importer's pictures, for a view with no PDF: the motion PNG is the motion picture, and the sharp picture is drawn
// from the SVG (in the page's points), or from the PNG when there is no SVG. The record's page size is the page. Both
// pictures are of the page as it is, so they are drawn turned by the view's turn, as the PDF is.
async function openPictures(view) {
	const png = await loadImage(view.drawing_png);
	const turn = normalizeTurn(view.turn);
	const width = view.page_width || png.naturalWidth;
	const height = view.page_height || png.naturalHeight;
	const shown = turnedPage(turn, { width, height });
	const pngSize = { width: png.naturalWidth, height: png.naturalHeight };
	const pngShown = turnedPage(turn, pngSize);
	const motion = canvasOf(pngShown.width, pngShown.height);
	const motionContext = motion.getContext("2d");
	motionContext.setTransform(...turnedCanvasTransform(turn, pngSize, 0, 0, 1));
	motionContext.drawImage(png, 0, 0);
	// The SVG is read once, when it is first needed; a failure falls back to the PNG.
	let sharpSource = null;
	const sharpPicture = () =>
		(sharpSource ??= view.drawing_svg
			? loadImage(view.drawing_svg).then(
					(svg) => ({ image: svg, width, height }),
					() => ({ image: png, ...pngSize })
				)
			: Promise.resolve({ image: png, ...pngSize }));
	const pagePoint = toPaper(turn, { width, height });
	let destroyed = false;
	return {
		width,
		height,
		shown,
		motion,
		ready: Promise.resolve(),
		sharpen(region, pxPerPt) {
			const x0 = Math.max(0, region.x0);
			const y0 = Math.max(0, region.y0);
			const x1 = Math.min(shown.width, region.x1);
			const y1 = Math.min(shown.height, region.y1);
			const scale = pixelsPerPoint(pxPerPt, x1 - x0, y1 - y0);
			// The same region on the page as it is, which the pictures are of.
			const [ax, ay] = pagePoint(x0, y0);
			const [bx, by] = pagePoint(x1, y1);
			const onPage = { x0: Math.min(ax, bx), y0: Math.min(ay, by), x1: Math.max(ax, bx), y1: Math.max(ay, by) };
			let cancelled = false;
			const promise = sharpPicture().then((picture) => {
				if (cancelled || destroyed) throw new Error("cancelled");
				const canvas = canvasOf((x1 - x0) * scale, (y1 - y0) * scale);
				const context = canvas.getContext("2d");
				context.fillStyle = "white";
				context.fillRect(0, 0, canvas.width, canvas.height);
				const { sx, sy, sw, sh } = sourceRect(onPage, width, height, picture.width, picture.height);
				context.setTransform(...turnedCanvasTransform(turn, { width, height }, x0, y0, scale));
				context.drawImage(picture.image, sx, sy, sw, sh, onPage.x0, onPage.y0, onPage.x1 - onPage.x0, onPage.y1 - onPage.y0);
				return { canvas, x: x0, y: y0, width: x1 - x0, height: y1 - y0 };
			});
			return { promise, cancel: () => (cancelled = true) };
		},
		destroy() {
			destroyed = true;
		},
	};
}
