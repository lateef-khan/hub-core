// License: MIT
// The Heat layer of a map (Leaflet.heat): the map glows where the points crowd. A box on the map (Leaflet's own layers
// control) turns it on and off; it starts off.
const RADIUS = 35;

export function addHeat(L, map) {
	// Leaflet.heat draws a point at full strength only at its `maxZoom` and halves it for each zoom level out. Its default,
	// the map's top zoom, leaves almost nothing to see on a city-wide map; the zoom the map shows keeps each point whole.
	const heat = L.heatLayer([], { radius: RADIUS, maxZoom: map.getZoom() });
	map.on("zoomend", () => heat.setOptions({ maxZoom: map.getZoom() }));

	const label = window.__ ? window.__("Heat") : "Heat";
	L.control.layers(null, { [label]: heat }, { collapsed: false }).addTo(map);
	return heat;
}

// `[lat, lng]` of each point `{ lat, lng }` that has a place.
export function heatPoints(points) {
	return points.filter((point) => point.lat != null && point.lng != null).map((point) => [point.lat, point.lng]);
}
