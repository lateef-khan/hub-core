// License: MIT
// One tile setting for every map (maps/tiles.py): the framework's Map view, its form maps and the shared map all draw
// `frappe.utils.map_defaults.tiles.default_tile`. `tiles` is the boot's `{ url, attribution, geocoder_attribution }`; a
// blank URL keeps the framework's own OpenStreetMap tiles.
export function applyTiles(defaults, tiles) {
	if (!tiles) return;

	const tile = defaults.tiles.default_tile;
	if (tiles.url) {
		tile.url = tiles.url;
		tile.options = { ...tile.options, attribution: tiles.attribution };
	}

	if (tiles.geocoder_attribution) {
		const credits = [tile.options.attribution, tiles.geocoder_attribution].filter(Boolean);
		tile.options = { ...tile.options, attribution: credits.join(" | ") };
	}
}
