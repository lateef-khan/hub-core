// License: MIT
// The view of a map around one searched place: centred on it, and just big enough for its nearest points, so the place
// does not look tiny among points far away. No Leaflet here, so it can be tested without a map.

export const NEAREST = 10;
const EARTH_KM = 6371;

/**
 * `[[south, west], [north, east]]`: a box centred on `origin` that holds its `count` nearest `points` (the ones with a
 * place), as Leaflet's `fitBounds` takes it. With no such point, the box is the origin alone.
 */
export function nearBounds(origin, points, count = NEAREST) {
	const nearest = points
		.filter((point) => point.lat != null && point.lng != null)
		.map((point) => ({ point, km: haversineKm(origin, point) }))
		.sort((a, b) => a.km - b.km)
		.slice(0, count)
		.map(({ point }) => point);

	const latSpan = Math.max(0, ...nearest.map((point) => Math.abs(point.lat - origin.lat)));
	const lngSpan = Math.max(0, ...nearest.map((point) => Math.abs(point.lng - origin.lng)));
	return [
		[origin.lat - latSpan, origin.lng - lngSpan],
		[origin.lat + latSpan, origin.lng + lngSpan],
	];
}

// Only ranks the points, so the server's own distance (service/contractors/utils/distance.py) need not match it to the metre.
function haversineKm(a, b) {
	const rad = Math.PI / 180;
	const dLat = (b.lat - a.lat) * rad;
	const dLng = (b.lng - a.lng) * rad;
	const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) ** 2;
	return 2 * EARTH_KM * Math.asin(Math.sqrt(h));
}
