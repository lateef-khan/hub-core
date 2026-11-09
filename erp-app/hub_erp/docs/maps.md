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

The **Geocode all addresses** button asks for every Address that has no point for its text yet: for a site that turns
geocoding on with Addresses already saved, or that changed its provider. It runs in the background
(`frappe.enqueue` with a fixed job id, so a second press while it runs adds nothing).

Each Address gets a **Map** section: `latitude` and `longitude` (named so that Frappe's own Map view shows Addresses) and
**Point**:

- **Found**: the provider placed the text.
- **Not found**: the provider found no match. Correct the text, or type the point and pick "Set by hand".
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
