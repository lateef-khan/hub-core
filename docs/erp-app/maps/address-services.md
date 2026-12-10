# Address services (`geolocation/`)

An address service turns typed text into places. It does one job or both:

- **Suggest**: the places that match what a person is typing in an address box (see
  [Address suggestions](address-suggestions.md#address-suggestions-geolocationautocomplete)).
- **Geocode**: the point (latitude and longitude) of the whole text of an Address.

All settings are on the **Geolocation Settings** page:

| Field | Does |
| --- | --- |
| Enable Address Autocompletion | Suggestions under every address box, in the Desk and the shop |
| Address Services | The services, in the order they are asked: each row is a Service, its API Key, the Base URL of a self-hosted Nominatim, and Show Service Credit (on by default; off: the suggestion list and the maps do not name the service) |
| Geocode addresses | On: each Address gets the point of its text when it is saved |
| Distance Unit | km or mi, for the distances the maps and the Contractor Explorer show |
| Tile URL | The tiles of every map (see [Tiles](tiles.md#tiles-mapstilespy)). Blank: OpenStreetMap's |
| Tile Attribution | The credit line the tile provider asks for |

The framework's Provider, API Key and Base URL fields are hidden: the Address Services table holds the services now.

The order the services are asked in, and what happens when one fails, is in [The order, and when a service fails](service-order.md#the-order-and-when-a-service-fails).

## The services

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

## One shape, one cleaner

Every service gives the same `Place` (`geolocation/types/place.py`): line 1, city, county, state, postal code, country,
the point, and the service it came from. `geolocation/normalize.py` cleans it, so every service reads the same:

- the country is the ERP's Country name;
- the state, in any country, is the code of Hub Core's list of states and provinces (ISO 3166-2, see [State / Province](../state-province.md)):
  "Texas" is `TX`, "Brandenburg" is `BB`. A state the list has no one row for is kept as the service gave it;
- a US zip is 5 digits or ZIP+4 (`12345-6789`), and a US street has its type and its
  direction words short ("411 Woody Hayes Dr", "1600 Pennsylvania Ave NW"), by USPS Publication 28;
- an address in another country keeps the service's own postal code and street style.
