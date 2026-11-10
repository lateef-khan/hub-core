# License: MIT
"""Each provider turns an address into a point. The answers are the provider's own: Nominatim's was recorded from
nominatim.openstreetmap.org on 2026-11-09, and Geoapify's and HERE's are the examples in their API docs."""

from unittest import mock

import pytest

from hub_erp.geocoding.providers import geoapify, here, nominatim
from hub_erp.geocoding.types.geocoder_settings import GeocoderSettings
from hub_erp.geocoding.types.geocoding_error import GeocodingError
from hub_erp.geocoding.types.point import Point

SETTINGS = GeocoderSettings(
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

# https://apidocs.geoapify.com/docs/geocoding/forward-geocoding/ (the "geocoding JSON object example", format=json)
GEOAPIFY_ANSWER = {
	"results": [
		{
			"lon": -122.43941302945888,
			"lat": 47.25094496732003,
			"formatted": "1313 Broadway, Tacoma, WA 98402, United States of America",
		}
	],
	"query": {"text": "1313 Broadway, Tacoma, WA 98402, United States of America"},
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
	if status >= 400:
		response.raise_for_status.side_effect = Exception(f"HTTP {status}")
	return response


@pytest.fixture
def get():
	with mock.patch("requests.get") as get:
		yield get


def test_nominatim_gives_the_point_of_its_first_place(get):
	get.return_value = answer(NOMINATIM_ANSWER)

	point = nominatim.Nominatim(SETTINGS).geocode("411 Woody Hayes Dr, Columbus, OH 43210, United States")

	assert point == Point(40.0016458, -83.0197374)


def test_nominatim_is_asked_with_a_user_agent_that_names_the_site(get):
	# The public server refuses a request with Python's default User-Agent (its usage policy).
	get.return_value = answer(NOMINATIM_ANSWER)

	nominatim.Nominatim(SETTINGS).geocode("411 Woody Hayes Dr")

	url = get.call_args.args[0]
	assert url == "https://nominatim.example.org/search"
	assert get.call_args.kwargs["headers"]["User-Agent"] == "hub_erp (+https://erp.example.com)"


def test_geoapify_gives_the_point_of_its_first_result(get):
	get.return_value = answer(GEOAPIFY_ANSWER)

	point = geoapify.Geoapify(SETTINGS).geocode("1313 Broadway, Tacoma, WA 98402")

	assert point == Point(47.25094496732003, -122.43941302945888)
	assert get.call_args.args[0] == "https://api.geoapify.com/v1/geocode/search"
	assert get.call_args.kwargs["params"]["apiKey"] == "key"


def test_here_gives_the_point_of_its_first_item(get):
	get.return_value = answer(HERE_ANSWER)

	point = here.Here(SETTINGS).geocode("240 Washington St., Boston")

	assert point == Point(42.35814, -71.05765)
	assert get.call_args.args[0] == "https://geocode.search.hereapi.com/v1/geocode"


@pytest.mark.parametrize(
	("provider", "empty"),
	[(nominatim.Nominatim, []), (geoapify.Geoapify, {"results": []}), (here.Here, {"items": []})],
)
def test_an_address_the_provider_cannot_place_has_no_point(get, provider, empty):
	get.return_value = answer(empty)

	assert provider(SETTINGS).geocode("zzzz no such place qqqq") is None


@pytest.mark.parametrize("provider", [nominatim.Nominatim, geoapify.Geoapify, here.Here])
def test_a_refused_call_is_a_geocoding_error_so_the_job_tries_again(get, provider):
	get.return_value = answer({}, status=429)

	with pytest.raises(GeocodingError):
		provider(SETTINGS).geocode("411 Woody Hayes Dr")
