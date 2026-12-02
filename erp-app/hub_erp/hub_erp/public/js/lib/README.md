# Leaflet plugins

Each folder is a plugin's own built files, copied unchanged from its npm package, with its licence. They are plain
scripts that add to the global `L` of the framework's own Leaflet (1.2.0, `frappe/public/js/lib/leaflet`), as the framework's own
Leaflet plugins in that folder do, so `map/load_leaflet.js` loads them with `frappe.require` after it. They are not
bundled: the framework's build has no loader for the images a plugin's CSS names.

| Folder | Package | Version | Licence | Why this version |
| --- | --- | --- | --- | --- |
| `leaflet_extra_markers/` | [leaflet-extra-markers](https://github.com/coryasilva/Leaflet.ExtraMarkers) | 1.2.2 | MIT (`LICENSE.txt`) | Takes Leaflet 0.5 to 1.x; 2.0 asks for Leaflet 1.9.4 |
| `leaflet_heat/` | [leaflet.heat](https://github.com/Leaflet/Leaflet.heat) | 0.2.0 | BSD-2-Clause (`LICENSE.txt`) | The last release; it takes Leaflet 0.7 and 1.x |
| `leaflet_markercluster/` | [leaflet.markercluster](https://github.com/Leaflet/Leaflet.markercluster) | 1.2.0 | MIT (`LICENSE.txt`) | Released for Leaflet 1.2; 1.4 and later ask for Leaflet 1.3.1 or later |

Each was tried on the framework's Leaflet 1.2.0 in a lab site before it was added (the maps design report).
