// License: MIT
// In `app_include_js` and `web_include_js`: sets the tiles of every map on the page from the boot (map/tiles.js), before
// any map is drawn.
import { applyTiles } from "./map/tiles.js";

if (window.frappe?.utils?.map_defaults) {
	applyTiles(frappe.utils.map_defaults, frappe.boot?.hub_map_tiles);
}
