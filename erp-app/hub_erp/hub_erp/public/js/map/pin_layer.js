// License: MIT
// The pins of a map, for the shared map (MapPanel.vue) and Frappe's Map view (address_map_view.bundle.js): a pin for each
// point that has a place, in a cluster group (Leaflet.markercluster), so pins close together show as one numbered circle
// until the map is zoomed in. A point is `{ id, lat, lng, label }`; `pick(id)` runs when its pin is clicked.
export function pinLayer(L, points, { pick } = {}) {
	const layer = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 40 });
	for (const point of points) {
		if (point.lat == null || point.lng == null) {
			continue;
		}

		const pin = L.marker([point.lat, point.lng], { title: point.label });
		pin.hubPoint = point;
		if (pick) {
			pin.on("click", () => pick(point.id));
		}

		layer.addLayer(pin);
	}

	return layer;
}
