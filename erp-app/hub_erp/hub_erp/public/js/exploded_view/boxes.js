// License: MIT
// The geometry of the hotspot editor: plain functions on boxes `{x, y, w, h}` in PDF points, no DOM. A page is
// `{width, height}` in points. Every function returns a new box that lies inside the page and is at least `MIN_SIZE` wide
// and high, with coordinates rounded to hundredths of a point (what the form stores).

// The smallest box, in points, and the box a click makes when the drawing has no callout to copy the size from.
export const MIN_SIZE = 2;
export const FALLBACK_SIZE = { w: 8, h: 6 };
// How near a screen pixel must be to a handle to take it.
export const HANDLE_PX = 9;
export const HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

const hundredths = (value) => Math.round(value * 100) / 100;

/** `box` pulled inside `page`: no smaller than `MIN_SIZE`, no larger than the page. */
export function clampBox(box, page) {
	const w = Math.min(page.width, Math.max(MIN_SIZE, box.w));
	const h = Math.min(page.height, Math.max(MIN_SIZE, box.h));
	return {
		x: hundredths(Math.min(page.width - w, Math.max(0, box.x))),
		y: hundredths(Math.min(page.height - h, Math.max(0, box.y))),
		w: hundredths(w),
		h: hundredths(h),
	};
}

/** `box` moved by (dx, dy), stopping at the page edge. */
export function moveBox(box, dx, dy, page) {
	return clampBox({ ...box, x: box.x + dx, y: box.y + dy }, page);
}

/** `box` with the edge or corner `handle` ("n", "se", ...) dragged by (dx, dy). The opposite edge stays where it is, and a
 * box cannot be dragged inside out: it stops at `MIN_SIZE`. */
export function resizeBox(box, handle, dx, dy, page) {
	let left = box.x;
	let top = box.y;
	let right = box.x + box.w;
	let bottom = box.y + box.h;
	if (handle.includes("w")) left = Math.min(Math.max(0, left + dx), right - MIN_SIZE);
	if (handle.includes("e")) right = Math.max(Math.min(page.width, right + dx), left + MIN_SIZE);
	if (handle.includes("n")) top = Math.min(Math.max(0, top + dy), bottom - MIN_SIZE);
	if (handle.includes("s")) bottom = Math.max(Math.min(page.height, bottom + dy), top + MIN_SIZE);
	return clampBox({ x: left, y: top, w: right - left, h: bottom - top }, page);
}

/** The box with two opposite corners `a` and `b` ([x, y]), dragged out in any direction. */
export function boxFromPoints(a, b, page) {
	return clampBox({ x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(a[0] - b[0]), h: Math.abs(a[1] - b[1]) }, page);
}

/** A box of `size` ({w, h}) centred on `point` ([x, y]). */
export function boxAround(point, size, page) {
	return clampBox({ x: point[0] - size.w / 2, y: point[1] - size.h / 2, w: size.w, h: size.h }, page);
}

/** True when `box` has a number for each of x, y, w and h (a row added in the form's grid has none yet). */
export function hasBox(box) {
	return [box.x, box.y, box.w, box.h].every(Number.isFinite);
}

/** The width and height most boxes have: the median of each, so one odd box does not set it. Rows with no box are left out. */
export function typicalSize(all) {
	const boxes = all.filter((box) => Number.isFinite(box.w) && Number.isFinite(box.h));
	if (!boxes.length) return { ...FALLBACK_SIZE };
	const median = (values) => {
		const sorted = [...values].sort((a, b) => a - b);
		const middle = sorted.length >> 1;
		return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
	};
	return { w: hundredths(median(boxes.map((box) => box.w))), h: hundredths(median(boxes.map((box) => box.h))) };
}

/** The point of each handle of `box`. */
export function handlePoints(box) {
	const { x, y, w, h } = box;
	return { nw: [x, y], n: [x + w / 2, y], ne: [x + w, y], e: [x + w, y + h / 2], se: [x + w, y + h], s: [x + w / 2, y + h], sw: [x, y + h], w: [x, y + h / 2] };
}

/** The handle of `box` under `point` ([x, y] in points) when the camera shows `k` pixels per point, or null. The reach is
 * `HANDLE_PX` screen pixels, but never more than a third of the box's side, so the handles of a small box leave its middle
 * free to grab. A corner wins over an edge. */
export function handleAt(box, point, k) {
	const reachX = Math.min(HANDLE_PX / k, box.w / 3);
	const reachY = Math.min(HANDLE_PX / k, box.h / 3);
	const points = handlePoints(box);
	for (const name of ["nw", "ne", "se", "sw", "n", "e", "s", "w"]) {
		const [hx, hy] = points[name];
		if (Math.abs(point[0] - hx) <= reachX && Math.abs(point[1] - hy) <= reachY) return name;
	}
	return null;
}

/** True when `point` is inside `box`. */
export function contains(box, point) {
	return point[0] >= box.x && point[0] <= box.x + box.w && point[1] >= box.y && point[1] <= box.y + box.h;
}
