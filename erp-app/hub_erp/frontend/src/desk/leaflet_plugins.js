// License: MIT
// The Leaflet plugins of hub_erp/public/js/lib/, for the map tests. They are plain scripts that add to the global `L`:
// each runs as the page runs it after Leaflet. The path is from this package's folder, where `npm test` runs.
import { readFileSync } from "node:fs";

const LIB = "../hub_erp/public/js/lib/";
const FILES = [
	"leaflet_markercluster/leaflet.markercluster-src.js",
	"leaflet_extra_markers/js/leaflet.extra-markers.min.js",
	"leaflet_heat/leaflet-heat.js",
];

export function addLeafletPlugins() {
	for (const file of FILES) {
		new Function(readFileSync(LIB + file, "utf8")).call(window);
	}
}
