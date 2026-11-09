// License: MIT
// Frappe's own Leaflet (1.2.0, frappe/public/js/lib/leaflet), which its Map view and Geolocation field use, and the Leaflet
// plugins Hub ERP keeps in ../lib/ (see its README). A page loads them once, when the first map is drawn; a Desk page that
// drew a Map view has Leaflet already.
const LIB = "/assets/hub_erp/js/lib";

export const PLUGINS = [
	`${LIB}/leaflet_markercluster/leaflet.markercluster-src.js`,
	`${LIB}/leaflet_markercluster/MarkerCluster.css`,
	`${LIB}/leaflet_markercluster/MarkerCluster.Default.css`,
];

export async function loadLeaflet() {
	if (!window.L) {
		await window.frappe.require(["leaflet.bundle.js", "leaflet.bundle.css"]);
	}

	if (!window.L.markerClusterGroup) {
		await window.frappe.require(PLUGINS);
	}

	return window.L;
}
