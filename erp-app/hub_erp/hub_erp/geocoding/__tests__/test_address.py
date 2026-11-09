# License: MIT
"""The seams of address geocoding: `queue_geocode` (Address `on_update`), `geocode_address` (the merged job's work for one
Address) and `geocode_text` (the Explorer's typed Near). The provider is a stand-in; its answers are its own test's."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geocoding import address, lookup, settings
from hub_erp.geocoding.types.geocoding_error import GeocodingError
from hub_erp.geocoding.types.point import Point

STADIUM = Point(40.0016458, -83.0197374)


def address_row(**values):
	row = {
		"name": "Stadium-Shipping",
		"address_line1": "411 Woody Hayes Dr",
		"address_line2": "",
		"city": "Columbus",
		"county": "",
		"state": "OH",
		"pincode": "43210",
		"country": "United States",
		"geocode_status": "",
		"geocoded_hash": "",
		"latitude": 0,
		"longitude": 0,
	}
	row.update(values)
	return SimpleNamespace(**row, get=lambda field, default=None: row.get(field, default))


class Site:
	"""The parts of Frappe the module uses: one Address, Geolocation Settings, the cache and the merged job."""

	def __init__(self):
		self.saved = {"geocode_addresses": 1, "provider": "Fake", "api_key": "key"}
		self.address = address_row()
		self.written = {}
		self.cache = {}
		self.queued = []
		self.places = {"411 Woody Hayes Dr, Columbus, OH, 43210, United States": STADIUM}
		self.calls = []


@pytest.fixture
def site():
	fake = Site()

	class FakeGeocoder:
		attribution = ""

		def __init__(self, geocoder_settings):
			self.settings = geocoder_settings

		def geocode(self, text):
			fake.calls.append(text)
			if text == "offline":
				raise GeocodingError("no network")
			return fake.places.get(text)

	frappe = mock.MagicMock()
	doc = mock.MagicMock()
	doc.get.side_effect = lambda field, default=None: fake.saved.get(field, default)
	doc.get_password.side_effect = lambda field, raise_exception=True: fake.saved.get(field)
	frappe.get_cached_doc.return_value = doc
	frappe.get_hooks.return_value = {"Fake": ["fake.Geocoder"]}
	frappe.get_attr.return_value = FakeGeocoder
	frappe.local.lang = "en"
	frappe.db.get_value.side_effect = lambda doctype, name, fields, as_dict=False: (
		fake.address if name == fake.address.name else None
	)
	frappe.db.set_value.side_effect = lambda doctype, name, values, **kw: fake.written.update(values)
	frappe.cache.get_value.side_effect = lambda key: fake.cache.get(key)
	frappe.cache.set_value.side_effect = lambda key, value, expires_in_sec=None: fake.cache.update(
		{key: value}
	)
	with (
		mock.patch.object(address, "frappe", frappe),
		mock.patch.object(settings, "frappe", frappe),
		mock.patch.object(lookup, "frappe", frappe),
		mock.patch.object(settings, "get_url", return_value="https://erp.example.com"),
		mock.patch.object(settings.registry, "frappe", frappe),
		mock.patch.object(
			address.merged_jobs, "run_soon", side_effect=lambda job, keys, queue: fake.queued.extend(keys)
		),
	):
		yield fake


def test_a_new_address_is_queued_for_geocoding(site):
	address.queue_geocode(site.address)

	assert site.queued == ["Stadium-Shipping"]


def test_a_saved_address_whose_text_did_not_change_is_not_queued_again(site):
	site.address = address_row(geocoded_hash=address.text_hash(address.address_text(site.address)))

	address.queue_geocode(site.address)

	assert site.queued == []


def test_a_point_set_by_hand_is_kept(site):
	site.address = address_row(geocode_status="Set by hand")

	address.queue_geocode(site.address)

	assert site.queued == []


def test_with_geocoding_off_nothing_is_queued(site):
	site.saved["geocode_addresses"] = 0

	address.queue_geocode(site.address)

	assert site.queued == []


def test_the_job_stores_the_point_the_provider_found(site):
	address.geocode_address("Stadium-Shipping", [])

	assert site.calls == ["411 Woody Hayes Dr, Columbus, OH, 43210, United States"]
	assert site.written["latitude"] == 40.0016458
	assert site.written["longitude"] == -83.0197374
	assert site.written["geocode_status"] == "Found"
	assert site.written["geocoded_hash"] == address.text_hash(
		"411 Woody Hayes Dr, Columbus, OH, 43210, United States"
	)


def test_an_address_the_provider_cannot_place_is_marked_not_found_and_loses_its_old_point(site):
	site.address = address_row(address_line1="1 Nowhere Lane", latitude=40.0, longitude=-83.0)

	address.geocode_address("Stadium-Shipping", [])

	assert site.written["geocode_status"] == "Not found"
	assert site.written["latitude"] is None
	assert site.written["longitude"] is None


def test_a_provider_that_does_not_answer_fails_the_key_so_the_merged_job_tries_again(site):
	site.address = address_row(address_line1="offline", city="", state="", pincode="", country="")

	with pytest.raises(GeocodingError):
		address.geocode_address("Stadium-Shipping", [])

	assert site.written == {}


def test_a_typed_near_is_geocoded_once_and_then_read_from_the_cache(site):
	first = lookup.geocode_text("411 Woody Hayes Dr, Columbus, OH, 43210, United States")
	second = lookup.geocode_text("  411 Woody Hayes Dr,  Columbus, OH, 43210, United States ")

	assert first == second == STADIUM
	assert len(site.calls) == 1


def test_a_typed_near_with_no_match_is_none_and_also_cached(site):
	assert lookup.geocode_text("zzzz") is None
	assert lookup.geocode_text("zzzz") is None
	assert site.calls == ["zzzz"]
