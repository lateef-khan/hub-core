// License: MIT
// The framework's own Leaflet (1.2.0, frappe/public/js/lib/leaflet), which its Map view and Geolocation field use, and the Leaflet
// plugins Hub ERP keeps in ../lib/ (see its README). A page loads them once, when the first map is drawn; a Desk page that
// drew a Map view has Leaflet already.
const LIB = "/assets/hub_erp/js/lib";

export const PLUGINS = [
	`${LIB}/leaflet_markercluster/leaflet.markercluster-src.js`,
	`${LIB}/leaflet_markercluster/MarkerCluster.css`,
	`${LIB}/leaflet_markercluster/MarkerCluster.Default.css`,
	`${LIB}/leaflet_extra_markers/js/leaflet.extra-markers.min.js`,
	`${LIB}/leaflet_extra_markers/css/leaflet.extra-markers.min.css`,
	`${LIB}/leaflet_heat/leaflet-heat.js`,
];

export async function loadLeaflet() {
	// A page can hold an `L` that is not Leaflet: a plugin that ran first leaves a stub with only its own part. Only
	// Leaflet itself has a version. The plugins load after it, as they extend it.
	if (!window.L?.version) {
		await window.frappe.require(["leaflet.bundle.js", "leaflet.bundle.css"]);
	}

	if (!window.L.markerClusterGroup || !window.L.ExtraMarkers || !window.L.heatLayer) {
		await window.frappe.require(PLUGINS);
	}

	return window.L;
}
