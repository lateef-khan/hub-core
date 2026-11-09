// License: MIT
// Frappe's own Leaflet (1.2.0, frappe/public/js/lib/leaflet), which its Map view and Geolocation field use. A page loads it
// once, when the first map is drawn; a Desk page that drew a Map view has it already.
export async function loadLeaflet() {
	if (!window.L) {
		await window.frappe.require(["leaflet.bundle.js", "leaflet.bundle.css"]);
	}

	return window.L;
}
