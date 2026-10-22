// License: MIT
// The hotspots of a view (from `get_view`) made ready for the viewer: the area each one points at, and the hotspots
// grouped by the callout number they carry. A callout number may be drawn in several places; its BOM lines are the same
// at each (`lines`).
import { hasBox } from "./boxes.js";

/** The box of a hotspot grown to take in its leader ends: the area the camera frames. */
export function regionOf(hotspot) {
	let x0 = hotspot.x;
	let y0 = hotspot.y;
	let x1 = hotspot.x + hotspot.w;
	let y1 = hotspot.y + hotspot.h;
	for (const [ax, ay] of hotspot.anchors || []) {
		x0 = Math.min(x0, ax);
		y0 = Math.min(y0, ay);
		x1 = Math.max(x1, ax);
		y1 = Math.max(y1, ay);
	}
	return { x0, y0, x1, y1 };
}

/** The view's hotspots in order, each as `{index, callout, box, anchors, region, lines}`, and `byCallout`, a Map from a
 * callout number to its hotspots in the order they are drawn. A hotspot with no box (`hasBox`) is in neither search nor
 * `byCallout`, so nothing selects it. */
export function prepare(view) {
	const hotspots = view.hotspots.map((row, index) => {
		const anchors = row.anchors || [];
		return {
			index,
			callout: row.callout_number,
			box: { x: row.x, y: row.y, w: row.w, h: row.h },
			anchors,
			region: regionOf({ ...row, anchors }),
			lines: row.lines || [],
		};
	});
	const byCallout = new Map();
	for (const hotspot of hotspots.filter((spot) => hasBox(spot.box))) {
		if (!byCallout.has(hotspot.callout)) byCallout.set(hotspot.callout, []);
		byCallout.get(hotspot.callout).push(hotspot);
	}
	return { hotspots, byCallout };
}

/** The place after (`step` 1) or before (`step` -1) `hotspot` among the places its callout is drawn, wrapping round. */
export function neighbour(byCallout, hotspot, step) {
	const places = byCallout.get(hotspot.callout);
	return places[(places.indexOf(hotspot) + step + places.length) % places.length];
}
