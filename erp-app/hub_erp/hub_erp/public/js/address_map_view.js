// License: MIT
// Frappe's own Map view for a DocType whose place is a Link to an Address (Map Settings, hub_erp/maps/map_view.py). The
// List Client Script that Map Settings makes for the DocType calls `address_map_view`. Frappe runs that script after the
// DocType's own list scripts, so these settings are the last word:
// - `get_coords_method` turns on the Map entry of the view menu, which Frappe shows only for a DocType with a point field.
//   Frappe's Map view never calls it; it names the call below.
// - `refresh` runs after Frappe's Map view drew the page (it finds no point on the records), reads the points of the
//   records on the page from their Addresses, and draws them with the Map view's own `render_map_data`.
frappe.provide("hub_erp.maps");

hub_erp.maps.address_map_view = function (doctype) {
	const settings = (frappe.listview_settings[doctype] = frappe.listview_settings[doctype] || {});
	const own_refresh = settings.refresh;

	settings.get_coords_method = "hub_erp.maps.map_view.get_points";
	settings.refresh = (listview) => {
		own_refresh && own_refresh(listview);
		if (listview.view_name !== "Map") {
			return;
		}

		hub_erp.maps.draw_points(listview, doctype);
	};
};

hub_erp.maps.draw_points = async function (listview, doctype) {
	const names = listview.data.map((row) => row.name);
	if (!names.length) {
		return;
	}

	const points = await frappe.xcall("hub_erp.maps.map_view.get_points", { doctype, names });
	// The page may have moved on while the points were read.
	if (listview.data.length !== names.length || listview.data[0].name !== names[0]) {
		return;
	}

	listview.render_map_data(listview.get_coordinates_data(points));
	if (!listview.markerLayer) {
		return;
	}

	const labels = Object.fromEntries(points.map((point) => [point.name, point.label]));
	listview.markerLayer.eachLayer((group) => {
		const name = group.getLayers()[0].feature.properties.name;
		group.unbindPopup();
		group.bindPopup(
			`<b>${frappe.utils.escape_html(labels[name] || name)}</b><br>${frappe.utils.get_form_link(doctype, name, true)}`
		);
	});
};
