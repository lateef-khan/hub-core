// License: MIT
// The framework's own default tile (`frappe.utils.map_defaults`, frappe/public/js/frappe/utils/utils.js), and the boot's tile
// setting as maps/tiles.py sends it. Geoapify's free plan asks for "Powered by Geoapify" on the map.
import { describe, expect, it } from "vitest";

import { applyTiles } from "../tiles.js";

const OSM = "&copy; <a href=\"http://osm.org/copyright\">OpenStreetMap</a> contributors";

function frappeDefaults() {
	return { tiles: { default_tile: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", options: { attribution: OSM } } } };
}

describe("applyTiles", () => {
	it("draws every map with the tile URL of Geolocation Settings and its credit line", () => {
		const defaults = frappeDefaults();

		applyTiles(defaults, { url: "https://tiles.example.org/{z}/{x}/{y}.png", attribution: "© Example Tiles", geocoder_attribution: "" });

		expect(defaults.tiles.default_tile).toEqual({ url: "https://tiles.example.org/{z}/{x}/{y}.png", options: { attribution: "© Example Tiles" } });
	});

	it("keeps the framework's OpenStreetMap tiles when the setting is blank, and adds the geocoder's credit", () => {
		const defaults = frappeDefaults();

		applyTiles(defaults, { url: "", attribution: "", geocoder_attribution: "Powered by Geoapify" });

		expect(defaults.tiles.default_tile).toEqual({
			url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
			options: { attribution: `${OSM} | Powered by Geoapify` },
		});
	});

	it("leaves the maps as the framework draws them when the page has no tile setting", () => {
		const defaults = frappeDefaults();

		applyTiles(defaults, undefined);

		expect(defaults).toEqual(frappeDefaults());
	});
});
