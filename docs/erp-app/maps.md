# Maps

Hub ERP draws its maps with the framework's Leaflet and keeps one point for each place on the Address. Every other record
(a visit, a contractor) finds its point through its Address.

## Address services (`geolocation/`)

An address service turns typed text into places. It does one job or both:

- **Suggest**: the places that match what a person is typing in an address box (see
  [Address suggestions](#address-suggestions-geolocationautocomplete)).
- **Geocode**: the point (latitude and longitude) of the whole text of an Address.

All settings are on the **Geolocation Settings** page:

| Field | Does |
| --- | --- |
| Enable Address Autocompletion | Suggestions under every address box, in the Desk and the shop |
| Address Services | The services, in the order they are asked: each row is a Service, its API Key, the Base URL of a self-hosted Nominatim, and Show Service Credit (on by default; off: the suggestion list and the maps do not name the service) |
| Geocode addresses | On: each Address gets the point of its text when it is saved |
| Distance Unit | km or mi, for the distances the maps and the Contractor Explorer show |
| Tile URL | The tiles of every map (see [Tiles](#tiles-mapstilespy)). Blank: OpenStreetMap's |
| Tile Attribution | The credit line the tile provider asks for |

The framework's Provider, API Key and Base URL fields are hidden: the Address Services table holds the services now.

### The order, and when a service fails

`geolocation/registry.py` `ask_in_order` is the one place that picks a service, for suggestions and for geocoding. It
asks the first row that does the job. When that service does not answer (HTTP 402 or 429, which mean no credit or too
many calls; a refused key; a server error; a timeout; no network; an answer that is not JSON or not in the shape the
service's docs give), it asks the next row with the same text.

Each service has a circuit breaker ([pybreaker](https://github.com/danielfm/pybreaker), `geolocation/outages.py`), so a
service that is down is passed over for 10 minutes and a person typing does not wait for it on every key:

- It opens after 3 calls in a row that got no answer (a timeout, no network, a server error), or at once when the service
  itself says no (out of credit, too many calls, a refused key). One call that fails now and then opens nothing.
- Its state is in the cache Redis, so every web and worker process shares it, and a long job sees it close on time.
- After 10 minutes one call is let through. An answer closes the breaker; no answer opens it for 10 more minutes.

When a breaker opens, Hub Core writes one framework **Integration Request** (a log of a call to another
system), and the same line goes to `hub_erp.geolocation.log` at the ERROR level, which a production site keeps. Hub Core
sends no alert of its own and makes no Notification: the admins make the rule in the Notification list, and it fires on
that new Integration Request. It is written by a job queued at once, so the rollback of a failed job or request does not
drop it. One comes per outage, and the next only after the service has answered once more, or a day later if it never
does. A row whose service does only one job is passed over for the other.

The Integration Request holds what a message needs:

| Field | Holds | Example |
| --- | --- | --- |
| Integration Request Service (`integration_request_service`) | The service that went down | `Geoapify` |
| Description (`request_description`) | Why it did not answer | `Geoapify is out of credit.` |
| Data (`data`) | The service asked next, its name only; empty when none is left | `LocationIQ` |
| Error (`error`) | The service's answer | `Geoapify answered HTTP 503` |
| Status | Always `Failed` | |
| Reference Document Type and Name | Always Geolocation Settings, which marks it as an address service outage | |

**Set up the alert (once, in Desk).** Go to Setup > Notification > New:

1. Document Type: `Integration Request`. Send Alert On: `New`.
2. Condition Type: `Python`. Condition: `doc.reference_doctype == "Geolocation Settings"`. (Without it the rule also fires for each call of a partner send,
   which is an Integration Request too.)
3. Channel: `System Notification` (the bell), `Email`, or both. Under Recipients, add Receiver By Role `System Manager`, or
   the people you choose.
4. Subject: `{{ doc.request_description }}`
5. Message:

```
{{ doc.request_description }}
{% if doc.data %}{{ doc.data }} is in use.{% else %}No other address service is left, so address boxes are plain text boxes for now.{% endif %}
{{ doc.error }}
```

Until the rule exists nobody is told; the ERROR log line is still written. Hub Core makes no such Notification, so its text,
recipients and channel are the site's to set and change.

Geolocation Settings refuses to save a row whose service needs an API key (Geoapify, LocationIQ, HERE) and has none: it
could never answer, so it is no fallback (`geolocation/settings_check.py`).

When every service fails, an address box is a plain text box, and nothing blocks a save or an order. An Address whose
point could not be made is tried again (see below).

### The services

| Name in the list | Class | Suggests | Geocodes | Asks |
| --- | --- | --- | --- | --- |
| Geoapify | `providers/geoapify.py` | Yes | Yes | `api.geoapify.com/v1/geocode/autocomplete` and `/search`, with the API Key. Its free plan asks for "Powered by Geoapify" |
| LocationIQ | `providers/locationiq.py` | Yes | Yes | `api.locationiq.com/v1/autocomplete`, `/search` and `/lookup`, with the API Key. Its free plan asks for a "Search by LocationIQ.com" link |
| HERE | `providers/here.py` | No | Yes | `geocode.search.hereapi.com/v1/geocode` with the API Key |
| Nominatim | `providers/nominatim.py` | No | Yes | `<Base URL>/search` of a self-hosted Nominatim, with a User-Agent that names the site. The public server allows no bulk geocoding and no autocomplete |

Geoapify and LocationIQ both serve OpenStreetMap data, so either can stand in for the other. LocationIQ's terms let a
site keep its answers ("You can store response data forever", https://locationiq.com/tos), so its points are stored on
the Address like Geoapify's.

Another app adds a service by listing an `AddressService` subclass (`geolocation/service.py`) under
`hub_erp_address_services` in its hooks.py. A service has `suggest(text)`, `pick(id)` and `geocode(text)`; it writes the
ones it does.

### One shape, one cleaner

Every service gives the same `Place` (`geolocation/types/place.py`): line 1, city, county, state, postal code, country,
the point, and the service it came from. `geolocation/normalize.py` cleans it, so every service reads the same:

- the country is the ERP's Country name;
- the state, in any country, is the code of Hub Core's list of states and provinces (ISO 3166-2, see [State / Province](state-province.md)):
  "Texas" is `TX`, "Brandenburg" is `BB`. A state the list has no one row for is kept as the service gave it;
- a US zip is 5 digits or ZIP+4 (`12345-6789`), and a US street has its type and its
  direction words short ("411 Woody Hayes Dr", "1600 Pennsylvania Ave NW"), by USPS Publication 28;
- an address in another country keeps the service's own postal code and street style.

## Address suggestions (`geolocation/autocomplete/`)

Every box named `address_line1` or `address_line_1` gets a list of suggestions while a person types, in the Desk and in
the shop, with "Enable Address Autocompletion" on:

- **The Desk:** an Address form, its quick entry, a Warehouse's or any other form's address fields, and every dialog.
  The framework draws all of them with its Data control, so `public/js/address_autocomplete.js` (in `app_include_js`) adds the
  list to that control once, and a new screen gets it with no code. A list's filter box is left alone.
- **The shop's /cart:** Webshop's New Address pop-up for a signed-in customer is a framework dialog, so the same script (in
  `web_include_js`) covers it. The guest's "Your details" card is plain boxes: `guest_checkout.js` hands its two Address Line
  1 boxes (shipping and billing) to `hub_erp.address_autocomplete.attach`.

The list is one UI-kit part, `frontend/src/pages/address_suggestions/` (see [The UI-kit pages](frappe-ui-pages.md)),
the same in the Desk and the shop. The script loads it the first time a person types in such a box, with the build version
the server names, so a page that never uses it loads nothing.

- It asks after 3 letters and a pause of 300 ms in the typing, and drops an answer to older text.
- A row shows the street in bold and the city, state and zip under it; up to 5 rows. On a phone the rows are taller.
- The arrow keys move, Enter picks, Escape closes the list and keeps what was typed (not the dialog around it), and leaving
  the box closes it. A value the browser's autofill puts in the box opens no list, so autofill keeps working.
- The foot of the open list is a thin grey credit line: the service that answered ("Powered by Geoapify", "Search by
  LocationIQ.com") unless its row has Show Service Credit off, and "© OpenStreetMap contributors" for OpenStreetMap data.
- No match: one grey row, "No address found. Type the address yourself."
- When no service answers, or the call fails, the list does not open: the box is a plain text box, and nothing blocks a
  save or an order.

A pick fills the fields of the same screen from one name list (in `address_autocomplete.js`): Address Line 1, City,
County, Country, State (the country is set first, as the State box lists the states of its country), the postal code (`pincode`, `zip`, `zip_code`, `pin` or `postal_code`). A field the screen does
not have is skipped, and Address Line 2 is never changed. When the picked place is a whole street with no house number
(OpenStreetMap often knows the street but not the building) and the typed text starts with a number, that number is kept
in front: "411 Woody Hayes Dr" and a pick of "Woody Hayes Dr" give "411 Woody Hayes Dr". The map point is made after the
save, as above.

The two calls, `geolocation/autocomplete/api.py` `suggest(text)` and `pick(id, text)`, need a signed-in user (a shop guest is a
throwaway shopper by the time the cart shows its boxes). Each person has 150 calls in 10 minutes and each network address
600, so a bot cannot spend the services' free quota; text longer than 200 letters asks nothing. A suggestion's place is
kept in the cache for an hour, so a pick makes no second call; when it is gone, a service that can look a place up by
its id (LocationIQ) is asked. The key of a service never leaves the server.

The framework's "New Address" search (the dialog a Customer's or Supplier's New Address opens with autocompletion on) asks the
same services: its one server call is overridden (`override_whitelisted_methods`, `autocomplete/frappe_search.py`). It
counts against the same 600 calls of the network address.

## Geocoding (`geolocation/geocoding/`)

Each Address gets a **Map** section: `latitude` and `longitude` (named so that the framework's Map view shows Addresses) and
**Point**:

- **Found**: a service placed the text.
- **Not found**: the service found no match, and the point is 0, 0 (a Float field cannot be empty; every map treats 0, 0
  as no point). Correct the text, or type the point and pick "Set by hand".
- **Set by hand**: the point is kept when the text changes.

A save whose postal text changed (`address_line1` to `country`) puts the Address in a merged job
([Merged jobs](merged-jobs.md)), so a burst of saves makes no burst of jobs. A call to a service that times out, finds no
network or gets a server error is made once more 2 seconds later. When no service answers, the merged job tries the
Address again 1, 5 and 30 minutes later, then it goes to the Error Log. While every service's breaker is open, no service
is asked: the Address is left as it is, spends none of its tries, and waits until the first breaker lets a call through.
So one failure in the middle of **Geocode all addresses** leaves only that Address for later, and an outage leaves the
rest waiting, not failed. A daily job (`retry_missing_points`) asks again for each Address whose point is not made for its
text yet; one the service could not place is not asked again for the same text.

The **Geocode all addresses** button asks for every Address that has no point for its text yet: for a site that turns
geocoding on with Addresses already saved, or that changed its services. It runs in the background
(`frappe.enqueue` with a fixed job id, so a second press while it runs adds nothing).

`geolocation/geocoding/lookup.py` `geocode_text(text)` gives the point of a typed address or postal code, kept in the
cache for 30 days (a text with no match for 1 day).

## Tiles (`maps/tiles.py`)

Every map draws the tiles of `frappe.utils.map_defaults.tiles.default_tile`: the framework's Map view, the map of a Geolocation
field, and the shared map. **Tile URL** and **Tile Attribution** in Geolocation Settings change it for all of them at
once, with no code: any provider that serves XYZ tiles (`https://.../{z}/{x}/{y}.png`) works. Blank keeps the framework's
OpenStreetMap tiles, whose public server is for light use only.

The values ride in the page's boot, so a page asks for nothing more: the Desk's (`boot_session`) and the website's
(`update_website_context`, for Field Service). `public/js/map_tiles.bundle.js`, in `app_include_js` and
`web_include_js`, sets the default tile from them before any map is drawn. The credit line also names
each service of the Address Services table, since a service can ask for it ("Powered by Geoapify", "Search by
LocationIQ.com") and any of them may have placed a point.

The framework keeps each user's Desk boot in the cache, so a save of Geolocation Settings drops it: each user gets the new
tiles at their next page load.

## The framework's Map view through the Address (`maps/map_view.py`)

The framework's Map view (the Map entry of a list's view menu) draws a DocType that has a `location` field, or `latitude`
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
row taken out. The framework runs a Client Script after the DocType's list scripts, so it can turn the Map entry on and
draw the pins without a patch of the framework. The script calls `hub_erp.maps.address_map_view` (`public/js/address_map_view.bundle.js`,
in `app_include_js`), which reads the points of the records on the page from `get_points` and draws them with the Map
view's own code. `get_points` reads the records through the framework's `get_list`, so a user sees only the records they may
read; a record whose Address has no point has no pin. A user who may not read Addresses gets no pins.

## The shared map (`public/js/map/`)

`MapPanel.vue` is the map of the Field Service page and of the Contractor Explorer. Both builds import it, as they do the
shared list (`public/js/virtual_list/`); the UI-kit pages through `frontend/src/shared/map.js`.

It draws on the framework's Leaflet (1.2.0) and tiles (`frappe.utils.map_defaults`), loaded with `frappe.require` when the
first map is drawn (`load_leaflet.js`), so no map package is added. It takes points `{ id, lat, lng, label }`, draws a
pin for each one that has a place, fits the map to them (with an `origin`, to that place and its nearest points: see
[Near and distance](#near-and-distance-in-the-contractor-explorer)), and reports the point whose pin is clicked (`pick`).

### Hover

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

### Leaflet plugins (`public/js/lib/`)

The maps use Leaflet plugins rather than code of their own. Each is the plugin's built files with its licence (see
`public/js/lib/README.md` for the versions), loaded by `map/load_leaflet.js` after the framework's Leaflet:

- **Leaflet.markercluster** 1.2.0 (MIT): pins close together show as one numbered circle until the map is zoomed in; a
  click on it zooms to its pins. The shared map and the framework's Map view draw their pins with it (`map/pin_layer.js`).
- **Leaflet.ExtraMarkers** 1.2.2 (MIT): the pins, in the colour a point names (`colour`, one of the plugin's colour
  names; blue when it names none), so a map tells kinds of points apart with no icon code of its own.
- **Leaflet.heat** 0.2.0 (BSD-2-Clause): a heat layer, which glows where the points crowd (`map/heat_layer.js`).

### Heat

The framework's Map view (through Map Settings) and the Contractor Explorer's map have a **Heat** box (Leaflet's layers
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
whole list at once (`geolocation/geocoding/points.py`). A technician who may not read Addresses gets no point, as they get no address;
a contractor user gets the point exactly when they get the address.

## Near and distance in the Contractor Explorer

The Contractor Explorer measures how far each contractor's office is from one place, the **origin**:

- **Near** typed in the filters (an address or a postal code), geocoded with `geocode_text`. A text the provider does not
  place gives no distances, and the line above the grid says so.
- Else the visit Book visit picks for, when the user may read it: its Service Address, or the Customer's primary Address.

A contractor's office is its Supplier's primary Address (`supplier_primary_address`). The **Distance** column is the
straight line between the two points (the haversine formula, `service/contractors/utils/distance.py`), in the Distance
Unit of Geolocation Settings, to one decimal. A contractor with no office point has no distance. Distance does not rank the
contractors and does not filter them out: the area a contractor serves stays its postal code prefixes and territories.

With an origin, on the Desk page and in the Book visit dialog alike, the rows start sorted by distance, the nearest first,
and a contractor with no office point last (`startSorting` in `public/js/contractor_explorer/grid_keys.js`). The line above
the grid says which order is in use. A click on another heading sorts by that column, and **Rank by the rule** on that line
goes back to the assignment rule's order in one click. A new origin (another Near typed) starts with the nearest first
again. With no origin, a Near the provider does not place, or a Distance column the office has hidden on the Desk page,
the rows keep the rule's order.

A map shows the origin (an orange pin) and the office of each contractor loaded so far, with its distance, and a Heat box.
With an origin, the map centres on it and zooms to show it with the nearest 10 offices that have a point, fewer when fewer
are loaded (`public/js/map/near_view.js`). It zooms again only for a new origin: more rows coming in as the user scrolls,
or another sort, do not move it. With no origin, it fits every pin.
Where the map goes depends on the room the grid has, on the Desk page and in the Book visit dialog alike. From 1000 px wide
it sits to the right of the list, as tall as the list, and the mouse on a row lights its pin as the mouse on a pin lights
its row. Narrower, it sits above the list. The grid watches its own width, so the map moves when the window or the dialog is
resized. On the Desk page a **Hide map** button above the list gives the list the whole width, and **Show map** brings the
map back; the choice stays in the browser. The Book visit dialog has no buttons: its map is always shown.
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

