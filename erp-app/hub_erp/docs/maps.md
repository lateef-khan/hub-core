# Maps

Hub ERP draws its maps with Frappe's own Leaflet and keeps one point for each place on the Address. Every other record
(a visit, a contractor) finds its point through its Address.

## Geocoding (`geocoding/`)

Geocoding turns the text of an Address into a point (latitude and longitude). It uses the provider that Frappe's own
**Geolocation Settings** names for address autocomplete, with that page's API Key or Base URL.

Hub ERP adds a **Geocoding** section to Geolocation Settings:

| Field | Does |
| --- | --- |
| Geocode addresses | On: each Address gets the point of its text when it is saved |
| Geocoding Provider | The geocoder. Blank: the Provider above |
| Distance Unit | km or mi, for the distances the maps and the Contractor Explorer show |
| Tile URL | The tiles of every map (see [Tiles](#tiles)). Blank: OpenStreetMap's |
| Tile Attribution | The credit line the tile provider asks for |

The **Geocode all addresses** button asks for every Address that has no point for its text yet: for a site that turns
geocoding on with Addresses already saved, or that changed its provider. It runs in the background
(`frappe.enqueue` with a fixed job id, so a second press while it runs adds nothing).

Each Address gets a **Map** section: `latitude` and `longitude` (named so that Frappe's own Map view shows Addresses) and
**Point**:

- **Found**: the provider placed the text.
- **Not found**: the provider found no match, and the point is 0, 0 (a Float field cannot be empty; every map treats 0, 0
  as no point). Correct the text, or type the point and pick "Set by hand".
- **Set by hand**: the point is kept when the text changes.

A save whose postal text changed (`address_line1` to `country`) puts the Address in a merged job
([Merged jobs](merged-jobs.md)), so a burst of saves makes no burst of jobs. A provider that does not answer is tried 3
times, then the Address goes to the Error Log.

### Providers

| Name in the list | Class | Asks |
| --- | --- | --- |
| Geoapify | `providers/geoapify.py` | `api.geoapify.com/v1/geocode/search` with the API Key. Its free plan asks for "Powered by Geoapify" on the map |
| HERE | `providers/here.py` | `geocode.search.hereapi.com/v1/geocode` with the API Key |
| Nomatim | `providers/nominatim.py` | `<Base URL>/search` of a self-hosted Nominatim, with a User-Agent that names the site. The public server allows no bulk geocoding |

"Nomatim" is Frappe's own spelling of the name. Another app adds a geocoder by listing a `Geocoder` subclass under
`hub_erp_geocoders` in its hooks.py (`geocoding/registry.py`).

`geocoding/lookup.py` `geocode_text(text)` gives the point of a typed address or postal code, kept in Frappe's cache for
30 days (a text with no match for 1 day).

## Tiles (`maps/tiles.py`)

Every map draws the tiles of `frappe.utils.map_defaults.tiles.default_tile`: Frappe's Map view, the map of a Geolocation
field, and the shared map. **Tile URL** and **Tile Attribution** in Geolocation Settings change it for all of them at
once, with no code: any provider that serves XYZ tiles (`https://.../{z}/{x}/{y}.png`) works. Blank keeps Frappe's own
OpenStreetMap tiles, whose public server is for light use only.

The values ride in the page's boot, so a page asks for nothing more: the Desk's (`boot_session`) and the website's
(`update_website_context`, for Field Service). `public/js/map_tiles.bundle.js`, in `app_include_js` and
`web_include_js`, sets the default tile from them before any map is drawn. The credit line also names the geocoder when
a provider is set, since a provider can ask for it ("Powered by Geoapify").

Frappe keeps each user's Desk boot in the cache, so a save of Geolocation Settings drops it: each user gets the new
tiles at their next page load.

## Frappe's Map view through the Address (`maps/map_view.py`)

Frappe's own Map view (the Map entry of a list's view menu) draws a DocType that has a `location` field, or `latitude`
and `longitude` fields. A visit (Task) has neither: its place is its Service Address. **Map Settings** (Setup ›
Settings) lists each DocType whose place is a Link to an Address:

| Column | Does |
| --- | --- |
| DocType | The list that gets the Map view |
| Address Field | The field of that DocType that links to the Address |
| Label Field | What a pin shows. Empty: the record's ID |

The service seeds the row **Task**, Address Field `service_address`, Label Field `subject`, when Map Settings has no Task
row.

A save of Map Settings makes one List Client Script for each row, "Hub Core Map: <DocType>", and deletes the one of a
row taken out. Frappe runs a Client Script after the DocType's own list scripts, so it can turn the Map entry on and
draw the pins without a patch of Frappe. The script calls `hub_erp.maps.address_map_view` (`public/js/address_map_view.bundle.js`,
in `app_include_js`), which reads the points of the records on the page from `get_points` and draws them with the Map
view's own code. `get_points` reads the records through Frappe's `get_list`, so a user sees only the records they may
read; a record whose Address has no point has no pin. A user who may not read Addresses gets no pins.

## The shared map (`public/js/map/`)

`MapPanel.vue` is the map of the Field Service page and of the Contractor Explorer. Both builds import it, as they do the
shared list (`public/js/virtual_list/`); the frappe-ui pages through `frontend/src/shared/map.js`.

It draws on Frappe's own Leaflet (1.2.0) and tiles (`frappe.utils.map_defaults`), loaded with `frappe.require` when the
first map is drawn (`load_leaflet.js`), so no map package is added. It takes points `{ id, lat, lng, label }`, draws a
pin for each one that has a place, fits the map to them, and reports the point whose pin is clicked (`pick`).

### Hover

Every pin (the shared map's and the Map view's) shows its label in Leaflet's own tooltip while the mouse is on it, and
rises above its neighbours. The label is shown as text, never as HTML, and names the pin for a screen reader.

On a device with a mouse (`(hover: hover)`), the shared map also reports the point under the mouse (`hover`, an id or
null) and lights the pin of the `hovered` point in red, in front, with its tooltip open. A page with a list beside the map
lights both together:

- **Contractor Explorer:** the mouse on a row lights that contractor's pin; the mouse on a pin marks its row. The list
  draws only the rows on screen, so a pin marks its row only when the row is on screen; the list does not scroll, as
  it would jump while the mouse crosses the map.
- **Field Service:** List and Map are separate tabs, so a pin shows only its tooltip. On a phone a tap opens the job, as
  before.
- **Frappe's Map view** has no list beside the map: its pins get the tooltip, and a click opens the popup as before.

### Leaflet plugins (`public/js/lib/`)

The maps use Leaflet plugins rather than code of their own. Each is the plugin's own built files with its licence (see
`public/js/lib/README.md` for the versions), loaded by `map/load_leaflet.js` after Frappe's Leaflet:

- **Leaflet.markercluster** 1.2.0 (MIT): pins close together show as one numbered circle until the map is zoomed in; a
  click on it zooms to its pins. The shared map and Frappe's Map view draw their pins with it (`map/pin_layer.js`).
- **Leaflet.ExtraMarkers** 1.2.2 (MIT): the pins, in the colour a point names (`colour`, one of the plugin's colour
  names; blue when it names none), so a map tells kinds of points apart with no icon code of its own.
- **Leaflet.heat** 0.2.0 (BSD-2-Clause): a heat layer, which glows where the points crowd (`map/heat_layer.js`).

### Heat

Frappe's Map view (through Map Settings) and the Contractor Explorer's map have a **Heat** box (Leaflet's own layers
control) that turns the heat layer of the map's points on and off; it starts off. The shared map draws it when the caller
asks (`<MapPanel heat>`); the Field Service map has none.

Leaflet.heat draws a point at full strength only at its `maxZoom` and halves it for each zoom level out, and its default
`maxZoom` is the map's top zoom, so a city-wide map showed almost nothing. `heat_layer.js` sets `maxZoom` to the zoom the
map shows, each time it changes.

## The map of the jobs (Field Service)

An open-jobs tab of Field Service (Today, Earlier, Later, No day planned) has a **List | Map** switch. Map shows the tab's
jobs on the shared map, a pin at each job's Address, and a tap on a pin opens the job. List or Map is in the page's
address (`?view=map`), so the back button keeps it. Done and Offers have no map: a finished job and an offer show no
address.

The job calls give each job `lat`, `lng` and `label` (the customer's name, else the job's title) beside `address`:
`phone_visit.my_visits`, `done_visits` and `get_visit` for a technician, and the same calls of `contractors/portal.py` for
a contractor user. The point is the Service Address's (a visit with none: the Customer's primary Address), read for a
whole list at once (`geocoding/points.py`). A technician who may not read Addresses gets no point, as they get no address;
a contractor user gets the point exactly when they get the address.

## Near and distance in the Contractor Explorer

The Contractor Explorer measures how far each contractor's office is from one place, the **origin**:

- **Near** typed in the filters (an address or a postal code), geocoded with `geocode_text`. A text the provider does not
  place gives no distances, and the line above the grid says so.
- Else the visit Book visit picks for, when the user may read it: its Service Address, or the Customer's primary Address.

A contractor's office is its Supplier's primary Address (`supplier_primary_address`). The **Distance** column is the
straight line between the two points (the haversine formula, `service/contractors/utils/distance.py`), in the Distance
Unit of Geolocation Settings, to one decimal. A click on its heading sorts by it, the nearest first; a contractor with no
office point has no distance. Distance does not rank the contractors and does not filter them out: the area a
contractor serves stays its postal code prefixes and territories.

A map above the grid shows the origin (an orange pin) and the office of each contractor loaded so far, with its distance,
and a Heat box.
A click on an office scrolls to its row and marks it; in the Book visit dialog it also picks that contractor.

## Navigate

**Navigate** on a job of Field Service opens the phone's own map app, not one Hub Core names. The page builds the link
when the person taps, from the job's point (`lat`, `lng`, `label`), else its address text
(`frontend/src/pages/field_service/lib/navigate.js`):

| Device | Link | What opens |
| --- | --- | --- |
| Android | `geo:0,0?q=<lat>,<lng>(<label>)` | The default map app, or the phone asks which one |
| iPhone, iPad, Mac | `https://maps.apple.com/directions?destination=<lat>,<lng>` | Apple Maps, or the person's Navigation default where iOS has one (the EU from iOS 18.4, Japan from iOS 26.2) |
| Any other computer | Google's web directions (`maps_url`), in a new tab | The browser |

The device comes from the browser's User-Agent. On Android, `geo:` opens the place, and the person taps Directions. An
iPhone in a country with no Navigation default always gets Apple Maps: iOS gives a web page no way to know another
choice there.

