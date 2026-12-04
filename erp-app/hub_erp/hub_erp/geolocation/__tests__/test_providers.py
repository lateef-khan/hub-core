# License: MIT
"""Each address service turns its own answer into the one `Place` shape. The answers are the services' own:

- Nominatim's was recorded from nominatim.openstreetmap.org on 2026-11-09;
- Geoapify's is the "geocoding JSON object example" of https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/, the
  same result object its Address Autocomplete gives (https://apidocs.geoapify.com/docs/geocoding/address-autocomplete/);
- LocationIQ's are the examples of https://docs.locationiq.com/reference/autocomplete-2, /reference/search and
  /reference/lookup-1, and its error codes are https://docs.locationiq.com/docs/errors;
- HERE's is the example of https://docs.here.com/geocoding-and-search/docs/code-geocode-address."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import pytest
import requests

from hub_erp.geolocation.providers import geoapify, here, locationiq, nominatim
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.geolocation.types.service_settings import ServiceSettings

SETTINGS = ServiceSettings(
	api_key="key",
	base_url="https://nominatim.example.org",
	lang="en",
	user_agent="hub_erp (+https://erp.example.com)",
)

# https://nominatim.openstreetmap.org/search?q=411+Woody+Hayes+Dr,+Columbus,+OH+43210,+United+States&format=jsonv2&limit=1
NOMINATIM_ANSWER = [
	{
		"place_id": 369585703,
		"licence": "Data © OpenStreetMap contributors, ODbL 1.0. http://osm.org/copyright",
		"osm_type": "way",
		"osm_id": 119153498,
		"lat": "40.0016458",
		"lon": "-83.0197374",
		"category": "leisure",
		"type": "stadium",
		"place_rank": 30,
		"importance": 0.4899341726812682,
		"addresstype": "leisure",
		"name": "Ohio Stadium",
		"display_name": "Ohio Stadium, 411, Woody Hayes Drive, University District District 2, Columbus, Franklin County, Ohio, 43210, United States",
		"boundingbox": ["40.0003736", "40.0029220", "-83.0209930", "-83.0184866"],
	}
]

GEOAPIFY_ANSWER = {
	"results": [
		{
			"datasource": {
				"sourcename": "openstreetmap",
				"attribution": "© OpenStreetMap contributors",
				"license": "Open Database License",
				"url": "https://www.openstreetmap.org/copyright",
			},
			"housenumber": "1313",
			"street": "Broadway",
			"suburb": "G Street Neighborhood",
			"city": "Tacoma",
			"county": "Pierce County",
			"state": "Washington",
			"postcode": "98402",
			"country": "United States of America",
			"country_code": "us",
			"lon": -122.43941302945888,
			"lat": 47.25094496732003,
			"formatted": "1313 Broadway, Tacoma, WA 98402, United States of America",
			"address_line1": "1313 Broadway",
			"address_line2": "Tacoma, WA 98402, United States of America",
			"state_code": "WA",
			"result_type": "building",
			"place_id": "5194bdd3571f9c5ec0591fdef5f61ea04740f00102f90188669f1000000000c00203",
		}
	],
	"query": {"text": "1313 Broadway, Tacoma, WA 98402, United States of America"},
}

# The autocomplete example, shown as one place on its own.
LOCATIONIQ_AUTOCOMPLETE = {
	"place_id": "321978604508",
	"osm_id": "34633854",
	"osm_type": "way",
	"licence": "https://locationiq.com/attribution",
	"lat": "40.7484284",
	"lon": "-73.9856546198733",
	"class": "tourism",
	"type": "attraction",
	"display_name": "Empire State Building, 350, 5th Avenue, Korea Town, Midtown South, Manhattan, Manhattan Community Board 5, New York County, New York City, New York, 10001, United States of America",
	"display_place": "Empire State Building",
	"display_address": "350, 5th Avenue, Midtown South, New York City, New York, 10001, USA",
	"address": {
		"name": "Empire State Building",
		"house_number": "350",
		"road": "5th Avenue",
		"suburb": "Midtown South",
		"city": "New York City",
		"state": "New York",
		"postcode": "10001",
		"country": "United States of America",
		"country_code": "us",
	},
}

LOCATIONIQ_SEARCH = [
	{
		"place_id": "116136978",
		"licence": "https://locationiq.com/attribution",
		"osm_type": "way",
		"osm_id": "34633854",
		"lat": "40.74844205",
		"lon": "-73.98565890160751",
		"display_name": "Empire State Building, 350, 5th Avenue, Manhattan Community Board 5, Manhattan, New York County, New York, New York, 10001, USA",
		"class": "tourism",
		"type": "attraction",
		"address": {
			"attraction": "Empire State Building",
			"house_number": "350",
			"road": "5th Avenue",
			"neighbourhood": "Manhattan Community Board 5",
			"suburb": "Manhattan",
			"county": "New York County",
			"city": "New York",
			"state": "New York",
			"postcode": "10001",
			"country": "United States of America",
			"country_code": "us",
		},
	}
]

LOCATIONIQ_LOOKUP = {
	"place_id": 115462561,
	"licence": "https://locationiq.com/attribution",
	"osm_type": "way",
	"osm_id": 50637691,
	"lat": "52.399550700000006",
	"lon": "13.048066846939687",
	"display_name": "Brandenburger Tor, Brandenburger Straße, Historische Innenstadt, Innenstadt, Potsdam, Brandenburg, 14467, Germany",
	"class": "tourism",
	"type": "attraction",
	"address": {
		"tourism": "Brandenburger Tor",
		"road": "Brandenburger Straße",
		"suburb": "Historische Innenstadt",
		"city": "Potsdam",
		"state": "Brandenburg",
		"postcode": "14467",
		"country": "Germany",
		"country_code": "de",
	},
}

# https://docs.here.com/geocoding-and-search/docs/code-geocode-address (q=240 Washington St., Boston)
HERE_ANSWER = {
	"items": [
		{
			"title": "240 Washington St, Boston, MA 02108-4603, United States",
			"position": {"lat": 42.35814, "lng": -71.05765},
		},
		{
			"title": "240 Washington St, Boston, MA 02135-3508, United States",
			"position": {"lat": 42.34754, "lng": -71.14943},
		},
	]
}


def answer(json, status=200):
	response = mock.MagicMock(status_code=status)
	response.json.return_value = json
	return response


@pytest.fixture
def get():
	with mock.patch("requests.Session.request") as get:
		yield get


def test_nominatim_gives_the_point_of_its_first_place(get):
	get.return_value = answer(NOMINATIM_ANSWER)

	place = nominatim.Nominatim(SETTINGS).geocode("411 Woody Hayes Dr, Columbus, OH 43210, United States")

	assert (place.lat, place.lng) == (40.0016458, -83.0197374)


def test_nominatim_is_asked_with_a_user_agent_that_names_the_site(get):
	# The public server refuses a request with Python's default User-Agent (its usage policy).
	get.return_value = answer(NOMINATIM_ANSWER)

	nominatim.Nominatim(SETTINGS).geocode("411 Woody Hayes Dr")

	url = get.call_args.args[1]
	assert url == "https://nominatim.example.org/search"
	assert get.call_args.kwargs["headers"]["User-Agent"] == "hub_erp (+https://erp.example.com)"


def test_geoapify_geocodes_with_its_first_result(get):
	get.return_value = answer(GEOAPIFY_ANSWER)

	place = geoapify.Geoapify(SETTINGS).geocode("1313 Broadway, Tacoma, WA 98402")

	assert (place.lat, place.lng) == (47.25094496732003, -122.43941302945888)
	assert get.call_args.args[1] == "https://api.geoapify.com/v1/geocode/search"
	assert get.call_args.kwargs["params"]["apiKey"] == "key"


def test_geoapify_suggests_the_address_of_each_result(get):
	get.return_value = answer(GEOAPIFY_ANSWER)

	[place] = geoapify.Geoapify(SETTINGS).suggest("1313 Broad")

	assert get.call_args.args[1] == "https://api.geoapify.com/v1/geocode/autocomplete"
	assert get.call_args.kwargs["params"]["text"] == "1313 Broad"
	assert (place.line1, place.city, place.county, place.state, place.postcode) == (
		"1313 Broadway",
		"Tacoma",
		"Pierce County",
		"WA",
		"98402",
	)
	assert (place.country, place.country_code) == ("United States of America", "US")
	assert place.id == "5194bdd3571f9c5ec0591fdef5f61ea04740f00102f90188669f1000000000c00203"
	assert place.label == "1313 Broadway, Tacoma, WA 98402, United States of America"


def test_locationiq_suggests_the_address_of_each_place(get):
	get.return_value = answer(LOCATIONIQ_AUTOCOMPLETE)

	[place] = locationiq.LocationIQ(SETTINGS).suggest("350 5th Av")

	assert get.call_args.args[1] == "https://api.locationiq.com/v1/autocomplete"
	assert get.call_args.kwargs["params"]["key"] == "key"
	assert (place.line1, place.city, place.state, place.postcode, place.country_code) == (
		"350 5th Avenue",
		"New York City",
		"New York",
		"10001",
		"US",
	)
	assert (place.lat, place.lng) == (40.7484284, -73.9856546198733)
	# Its own lookup takes the OSM id with the type's first letter.
	assert place.id == "W34633854"


def test_locationiq_geocodes_with_its_first_place(get):
	get.return_value = answer(LOCATIONIQ_SEARCH)

	place = locationiq.LocationIQ(SETTINGS).geocode("350 5th Avenue, New York")

	assert get.call_args.args[1] == "https://api.locationiq.com/v1/search"
	assert (place.lat, place.lng) == (40.74844205, -73.98565890160751)
	assert place.county == "New York County"


def test_locationiq_picks_a_place_again_by_its_osm_id(get):
	get.return_value = answer(LOCATIONIQ_LOOKUP)

	place = locationiq.LocationIQ(SETTINGS).pick("W50637691")

	assert get.call_args.args[1] == "https://api.locationiq.com/v1/lookup"
	assert get.call_args.kwargs["params"]["osm_ids"] == "W50637691"
	assert (place.id, place.line1, place.city, place.postcode, place.country_code) == (
		"W50637691",
		"Brandenburger Straße",
		"Potsdam",
		"14467",
		"DE",
	)


def test_locationiqs_unable_to_geocode_is_no_match_not_an_outage(get):
	get.return_value = answer({"error": "Unable to geocode"}, status=404)
	service = locationiq.LocationIQ(SETTINGS)

	assert service.suggest("zzzz qqqq") == []
	assert service.geocode("zzzz qqqq") is None


def test_here_gives_the_point_of_its_first_item(get):
	get.return_value = answer(HERE_ANSWER)

	place = here.Here(SETTINGS).geocode("240 Washington St., Boston")

	assert (place.lat, place.lng) == (42.35814, -71.05765)
	assert get.call_args.args[1] == "https://geocode.search.hereapi.com/v1/geocode"


@pytest.mark.parametrize(
	("provider", "empty"),
	[
		(nominatim.Nominatim, []),
		(geoapify.Geoapify, {"results": []}),
		(here.Here, {"items": []}),
		(locationiq.LocationIQ, []),
	],
)
def test_an_address_the_provider_cannot_place_has_no_point(get, provider, empty):
	get.return_value = answer(empty)

	assert provider(SETTINGS).geocode("zzzz no such place qqqq") is None


PROVIDERS = [nominatim.Nominatim, geoapify.Geoapify, here.Here, locationiq.LocationIQ]


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
	("status", "kind"),
	[
		(401, FailureKind.REFUSED_KEY),
		(403, FailureKind.REFUSED_KEY),
		(402, FailureKind.OUT_OF_CREDIT),
		(429, FailureKind.RATE_LIMIT),
		(500, FailureKind.SERVER_ERROR),
		(503, FailureKind.SERVER_ERROR),
	],
)
def test_a_failed_answer_is_an_error_that_says_what_kind_of_failure_it_is(get, provider, status, kind):
	get.return_value = answer({}, status=status)

	with pytest.raises(ServiceError) as raised:
		provider(SETTINGS).geocode("411 Woody Hayes Dr")

	assert raised.value.kind == kind


def test_a_429_is_a_rate_limit_at_once_with_one_call_made():
	# The registry asks the next service at once (outages.py), so the service itself must not wait and ask again.
	calls = []

	class TooMany(BaseHTTPRequestHandler):
		def do_GET(self):
			calls.append(self.path)
			self.send_response(429)
			self.send_header("Retry-After", "60")
			self.send_header("Content-Length", "2")
			self.end_headers()
			self.wfile.write(b"{}")

		def log_message(self, *_args):
			pass

	server = ThreadingHTTPServer(("127.0.0.1", 0), TooMany)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	try:
		settings = ServiceSettings(
			api_key="", base_url=f"http://127.0.0.1:{server.server_port}", lang="en", user_agent="hub_erp"
		)
		with pytest.raises(ServiceError) as raised:
			nominatim.Nominatim(settings).geocode("411 Woody Hayes Dr")
	finally:
		server.shutdown()
		server.server_close()

	assert (raised.value.kind, len(calls)) == (FailureKind.RATE_LIMIT, 1)


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize(
	("error", "kind"),
	[
		(requests.ConnectionError("no route to host"), FailureKind.NO_NETWORK),
		(requests.ReadTimeout("read timed out"), FailureKind.TIMEOUT),
		(requests.ConnectTimeout("connect timed out"), FailureKind.TIMEOUT),
	],
)
def test_a_call_that_gets_no_answer_is_an_error_that_says_why(get, provider, error, kind):
	get.side_effect = error

	with pytest.raises(ServiceError) as raised:
		provider(SETTINGS).geocode("411 Woody Hayes Dr")

	assert raised.value.kind == kind


# Answers in a shape the service's docs do not give. The first two are the pydantic audit's probe (2026-11-19): a HERE
# item with no "position", and a Geoapify result whose "lat" is not a number.
@pytest.mark.parametrize(
	("ask", "wrong"),
	[
		(
			lambda service: here.Here(service).geocode("240 Washington St., Boston"),
			{"items": [{"title": "240 Washington St"}]},
		),
		(
			lambda service: geoapify.Geoapify(service).geocode("1313 Broadway"),
			{"results": [{**GEOAPIFY_ANSWER["results"][0], "lat": "n/a"}]},
		),
		(lambda service: geoapify.Geoapify(service).suggest("1313 Broad"), {"results": "1313 Broadway"}),
		(
			lambda service: nominatim.Nominatim(service).geocode("411 Woody Hayes Dr"),
			{"error": "Unable to geocode"},
		),
		(
			lambda service: nominatim.Nominatim(service).geocode("411 Woody Hayes Dr"),
			[{key: value for key, value in NOMINATIM_ANSWER[0].items() if key != "lat"}],
		),
		(lambda service: locationiq.LocationIQ(service).suggest("350 5th Av"), ["Empire State Building"]),
		(
			lambda service: locationiq.LocationIQ(service).pick("W50637691"),
			{**LOCATIONIQ_LOOKUP, "address": "Brandenburger Straße, Potsdam"},
		),
	],
)
def test_an_answer_in_a_shape_the_service_does_not_document_is_a_bad_answer(get, ask, wrong):
	# A bad answer is a ServiceError, so registry.ask_in_order asks the next service.
	get.return_value = answer(wrong)

	with pytest.raises(ServiceError) as raised:
		ask(SETTINGS)

	assert raised.value.kind == FailureKind.BAD_ANSWER
