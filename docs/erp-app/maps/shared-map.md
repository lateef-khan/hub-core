# The shared map (`public/js/map/`)

`MapPanel.vue` is the map of the Field Service page and of the Contractor Explorer. Both builds import it, as they do the
shared list (`public/js/virtual_list/`); the UI-kit pages through `frontend/src/shared/map.js`.

It draws on the framework's Leaflet (1.2.0) and tiles (`frappe.utils.map_defaults`), loaded with `frappe.require` when the
first map is drawn (`load_leaflet.js`), so no map package is added. It takes points `{ id, lat, lng, label }`, draws a
pin for each one that has a place, fits the map to them (with an `origin`, to that place and its nearest points: see
[Near and distance](contractor-explorer.md#near-and-distance-in-the-contractor-explorer)), and reports the point whose pin is clicked (`pick`).

## Hover

Every pin (the shared map's and the Map view's) shows its label in Leaflet's tooltip while the mouse is on it, and
rises above its neighbours. The label is shown as text, never as HTML, and names the pin for a screen reader.

On a device with a mouse (`(hover: hover)`), the shared map also reports the point under the mouse (`hover`, an id or
null) and lights the pin of the `hovered` point in red, in front, with its tooltip open. A page with a list beside the map
lights both together:

- **Contractor Explorer:** the mouse on a row lights that contractor's pin; the mouse on a pin marks its row. The list
  draws only the rows on screen, so a pin marks its row only when the row is on screen; the list does not scroll, as
  it would jump while the mouse crosses the map.
- **Field Service:** List and Map are separate tabs, so a pin shows only its tooltip. On a phone a tap opens the job, as
  before.
- **The framework's Map view** has no list beside the map: its pins get the tooltip, and a click opens the popup as before.

## Leaflet plugins (`public/js/lib/`)

The maps use Leaflet plugins rather than code of their own. Each is the plugin's built files with its licence (see
`public/js/lib/README.md` for the versions), loaded by `map/load_leaflet.js` after the framework's Leaflet:

- **Leaflet.markercluster** 1.2.0 (MIT): pins close together show as one numbered circle until the map is zoomed in; a
  click on it zooms to its pins. The shared map and the framework's Map view draw their pins with it (`map/pin_layer.js`).
- **Leaflet.ExtraMarkers** 1.2.2 (MIT): the pins, in the colour a point names (`colour`, one of the plugin's colour
  names; blue when it names none), so a map tells kinds of points apart with no icon code of its own.
- **Leaflet.heat** 0.2.0 (BSD-2-Clause): a heat layer, which glows where the points crowd (`map/heat_layer.js`).

## Heat

The framework's Map view (through Map Settings) and the Contractor Explorer's map have a **Heat** box (Leaflet's layers
control) that turns the heat layer of the map's points on and off; it starts off. The shared map draws it when the caller
asks (`<MapPanel heat>`); the Field Service map has none.

Leaflet.heat draws a point at full strength only at its `maxZoom` and halves it for each zoom level out, and its default
`maxZoom` is the map's top zoom, so a city-wide map showed almost nothing. `heat_layer.js` sets `maxZoom` to the zoom the
map shows, each time it changes.
