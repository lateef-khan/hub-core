// License: MIT
// The viewer's camera: plain functions, no DOM. A camera is {cx, cy, k}: the drawing point (in PDF points) at the centre
// of the stage, and the screen pixels per point. A page is {width, height} in points; a stage is {width, height} in pixels.

// How much of the stage the whole drawing fills at the overview, and how far in the camera may go (times the overview).
export const FIT_FILL = 0.96;
export const MAX_ZOOM = 12;
// The least pixels per point the camera may reach at the top of its range, so a drawing that fits a huge stage still zooms.
export const MIN_TOP_SCALE = 10;
// Pixels past the paper edge the centre may be dragged.
export const EDGE_MARGIN = 40;
// The path's rho (van Wijk & Nuij 2003, the value d3-zoom uses), and the length of a move in ms.
export const RHO = 1.25;
export const MIN_MS = 480;
export const MAX_MS = 950;

/** The scale limits of a stage and a page: `fit` shows the whole drawing, `max` is the closest the camera goes. */
export function limits(stage, page) {
	const fit = Math.min(stage.width / page.width, stage.height / page.height) * FIT_FILL;
	return { fit, max: Math.max(fit * MAX_ZOOM, MIN_TOP_SCALE) };
}

/** The camera at the overview: the whole drawing, centred. */
export function overview(stage, page) {
	return { cx: page.width / 2, cy: page.height / 2, k: limits(stage, page).fit };
}

/** The camera moved back inside its bounds: the scale between `fit` and `max`, and the centre so the stage never
 * shows more than `EDGE_MARGIN` pixels past the paper. A drawing smaller than the stage on one axis stays centred. */
export function clamp(camera, stage, page) {
	const { fit, max } = limits(stage, page);
	const k = Math.min(max, Math.max(fit, camera.k));
	const margin = EDGE_MARGIN / k;
	const halfWidth = stage.width / 2 / k;
	const halfHeight = stage.height / 2 / k;
	const along = (centre, half, size) =>
		size <= 2 * half ? size / 2 : Math.min(size - half + margin, Math.max(half - margin, centre));
	return { cx: along(camera.cx, halfWidth, page.width), cy: along(camera.cy, halfHeight, page.height), k };
}

/** The camera that frames `region` ({x0, y0, x1, y1} in points): `pad` points around it, between 2.2 and 4 times the
 * overview scale, so a part is large enough to inspect and a small one does not fill the stage. */
export function frame(region, stage, page, pad = 16) {
	const { fit } = limits(stage, page);
	const width = region.x1 - region.x0 + 2 * pad;
	const height = region.y1 - region.y0 + 2 * pad;
	const k = Math.max(fit * 2.2, Math.min(fit * 4, Math.min(stage.width / width, stage.height / height) * 0.9));
	return clamp({ cx: (region.x0 + region.x1) / 2, cy: (region.y0 + region.y1) / 2, k }, stage, page);
}

/** The drawing point under the stage pixel (sx, sy). */
export function toDrawing(camera, stage, sx, sy) {
	return [camera.cx + (sx - stage.width / 2) / camera.k, camera.cy + (sy - stage.height / 2) / camera.k];
}

/** The camera after zooming by `factor` with the drawing point under (sx, sy) staying under it. */
export function zoomAt(camera, stage, page, sx, sy, factor) {
	const [x, y] = toDrawing(camera, stage, sx, sy);
	const k = Math.min(limits(stage, page).max, Math.max(limits(stage, page).fit, camera.k * factor));
	return clamp({ k, cx: x - (sx - stage.width / 2) / k, cy: y - (sy - stage.height / 2) / k }, stage, page);
}

/** The smooth zoom path between two views, each [centre x, centre y, width of the drawing on the stage] (van Wijk &
 * Nuij). It moves position and scale together and pulls back a little on a long trip. Returns `{S, at}`: `S` is the
 * path's length, and `at(t)` for t from 0 to 1 gives the view in the same form. */
export function zoomPath(from, to, rho = RHO) {
	const [x0, y0, w0] = from;
	const [x1, y1, w1] = to;
	const dx = x1 - x0;
	const dy = y1 - y0;
	const d2 = dx * dx + dy * dy;
	const r2 = rho * rho;
	const r4 = r2 * r2;
	if (d2 < 1e-6) {
		const S = Math.log(w1 / w0) / rho;
		return { S, at: (t) => [x0 + t * dx, y0 + t * dy, w0 * Math.exp(rho * t * S)] };
	}
	const d1 = Math.sqrt(d2);
	const b0 = (w1 * w1 - w0 * w0 + r4 * d2) / (2 * w0 * r2 * d1);
	const b1 = (w1 * w1 - w0 * w0 - r4 * d2) / (2 * w1 * r2 * d1);
	const q0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0);
	const q1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1);
	const S = (q1 - q0) / rho;
	return {
		S,
		at: (t) => {
			const s = t * S;
			const c0 = Math.cosh(q0);
			const u = (w0 / (r2 * d1)) * (c0 * Math.tanh(rho * s + q0) - Math.sinh(q0));
			return [x0 + u * dx, y0 + u * dy, (w0 * c0) / Math.cosh(rho * s + q0)];
		},
	};
}

/** Cubic in-out easing: no overshoot. */
export function ease(t) {
	return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

/** The camera for the view [x, y, w] of a stage that is `stageWidth` wide. */
export function fromView([cx, cy, w], stageWidth) {
	return { cx, cy, k: stageWidth / w };
}

/** The length of a move along `path`, in ms: longer for a longer trip, between `MIN_MS` and `MAX_MS`. */
export function duration(path) {
	return Math.min(MAX_MS, Math.max(MIN_MS, ((Math.abs(path.S) * 1000 * RHO) / Math.SQRT2) * 0.55));
}
