// License: MIT
// The pins of a map, for the shared map (MapPanel.vue) and Frappe's Map view (address_map_view.bundle.js): a pin for each
// point that has a place, in a cluster group (Leaflet.markercluster), so pins close together show as one numbered circle
// until the map is zoomed in. A point is `{ id, lat, lng, label, colour }`; `pick(id)` runs when its pin is clicked.
// A pin is a Leaflet.ExtraMarkers icon in the point's colour, one of the plugin's names ("blue", "orange-dark", ...).
export const PIN_COLOUR = "blue";

export function pinIcon(L, colour) {
	return L.ExtraMarkers.icon({ shape: "circle", markerColor: colour || PIN_COLOUR, prefix: "", icon: "" });
}

export function pinLayer(L, points, { pick } = {}) {
	const layer = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 40 });
	for (const point of points) {
		if (point.lat == null || point.lng == null) {
			continue;
		}

		const pin = L.marker([point.lat, point.lng], { title: point.label, icon: pinIcon(L, point.colour) });
		pin.hubPoint = point;
		if (pick) {
			pin.on("click", () => pick(point.id));
		}

		layer.addLayer(pin);
	}

	return layer;
}
