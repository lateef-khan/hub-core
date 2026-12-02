// License: MIT
// The pins of a map, for the shared map (MapPanel.vue) and the framework's Map view (address_map_view.bundle.js): a pin for each
// point that has a place, in a cluster group (Leaflet.markercluster), so pins close together show as one numbered circle
// until the map is zoomed in. A point is `{ id, lat, lng, label, colour }`; `pick(id)` runs when its pin is clicked, and
// `hover(id)` when the mouse comes onto it (`hover(null)` when it leaves).
// A pin is a Leaflet.ExtraMarkers icon in the point's colour, one of the plugin's names ("blue", "orange-dark", ...). Its
// label shows in Leaflet's own tooltip while the mouse is on it, and the pin rises above its neighbours.
export const PIN_COLOUR = "blue";
// The pin of the hovered point, as the row under the mouse names it.
export const HOVER_COLOUR = "red";
const FRONT = 1000;

export function pinIcon(L, colour) {
	return L.ExtraMarkers.icon({ shape: "circle", markerColor: colour || PIN_COLOUR, prefix: "", icon: "" });
}

export function pinLayer(L, points, { pick, hover } = {}) {
	const layer = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 40 });
	for (const point of points) {
		if (point.lat == null || point.lng == null) {
			continue;
		}

		const pin = L.marker([point.lat, point.lng], { icon: pinIcon(L, point.colour), riseOnHover: true });
		pin.hubPoint = point;
		pin.bindTooltip(plainText(point.label), { direction: "top", offset: [0, -36] });
		pin.on("add", () => nameElement(pin));
		if (pick) {
			pin.on("click", () => pick(point.id));
		}

		if (hover) {
			pin.on("mouseover", () => hover(point.id));
			pin.on("mouseout", () => hover(null));
		}

		layer.addLayer(pin);
	}

	return layer;
}

// Lights `pin` (its point is the hovered one) or puts it back: the hover colour, in front, with its tooltip open.
export function highlightPin(L, pin, on) {
	pin.setIcon(pinIcon(L, on ? HOVER_COLOUR : pin.hubPoint.colour));
	nameElement(pin);
	pin.setZIndexOffset(on ? FRONT : 0);
	if (on) {
		pin.openTooltip();
	} else {
		pin.closeTooltip();
	}
}

// The tooltip is the label a mouse sees; a screen reader gets it from the pin's element, which Leaflet.ExtraMarkers makes
// anew each time the cluster group puts the pin on the map or its icon changes.
function nameElement(pin) {
	pin.getElement()?.setAttribute("aria-label", pin.hubPoint.label ?? "");
}

// A label is a record's text: Leaflet would read a string as HTML.
function plainText(label) {
	const text = document.createElement("span");
	text.textContent = label ?? "";
	return text;
}
