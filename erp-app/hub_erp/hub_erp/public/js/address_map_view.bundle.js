// License: MIT
// The framework's own Map view for a DocType whose place is a Link to an Address (Map Settings, hub_erp/maps/map_view.py). The
// List Client Script that Map Settings makes for the DocType calls `address_map_view`. The framework runs that script after the
// DocType's own list scripts, so these settings are the last word:
// - `get_coords_method` turns on the Map entry of the view menu, which the framework shows only for a DocType with a point field.
//   The framework's Map view never calls it; it names the call below.
// - `refresh` runs after the framework's Map view drew the page (it finds no point on the records), reads the points of the
//   records on the page from their Addresses, and draws them with the shared pins (map/pin_layer.js) as the Map view's
//   `markerLayer`, which the Map view takes off again before it draws the next page, and as the points of a Heat box
//   (map/heat_layer.js), kept on the map.
import { addHeat, heatPoints } from "./map/heat_layer.js";
import { loadLeaflet } from "./map/load_leaflet.js";
import { pinLayer } from "./map/pin_layer.js";

frappe.provide("hub_erp.maps");

hub_erp.maps.address_map_view = function (doctype) {
	const settings = (frappe.listview_settings[doctype] = frappe.listview_settings[doctype] || {});
	const own_refresh = settings.refresh;

	settings.get_coords_method = "hub_erp.maps.map_view.get_points";
	settings.refresh = (listview) => {
		own_refresh?.(listview);
		if (listview.view_name !== "Map") {
			return;
		}

		draw_points(listview, doctype);
	};
};

async function draw_points(listview, doctype) {
	const names = listview.data.map((row) => row.name);
	if (!names.length) {
		listview.map.hubHeat?.setLatLngs([]);
		return;
	}

	const [L, points] = await Promise.all([
		loadLeaflet(),
		// `hub_erp.data` (hub_data.bundle.js) loads before this bundle, and an import would put a second store's code in it.
		hub_erp.data.read(doctype, "hub_erp.maps.map_view.get_points", { doctype, names }),
	]);
	// The page may have moved on while the points were read.
	if (listview.data.length !== names.length || listview.data[0].name !== names[0]) {
		return;
	}

	listview.markerLayer && listview.map.removeLayer(listview.markerLayer);
	const placed = points.map((point) => ({ id: point.name, lat: point.latitude, lng: point.longitude, label: point.label }));
	const pins = pinLayer(L, placed);
	pins.eachLayer((pin) => {
		const { id, label } = pin.hubPoint;
		pin.bindPopup(`<b>${frappe.utils.escape_html(label)}</b><br>${frappe.utils.get_form_link(doctype, id, true)}`);
	});
	listview.markerLayer = pins.addTo(listview.map);
	// The Map view makes a new map when it is set up again, so the Heat box lives on the map, not on the list view.
	listview.map.hubHeat = listview.map.hubHeat || addHeat(L, listview.map);
	listview.map.hubHeat.setLatLngs(heatPoints(placed));
	if (pins.getLayers().length) {
		listview.map.fitBounds(pins.getBounds(), { padding: [32, 32], maxZoom: 15 });
	}
}
