# Tiles (`maps/tiles.py`)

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
