# License: MIT
"""The seams of address geocoding: `queue_geocode` (Address `on_update`), `geocode_address` (the merged job's work for one
Address), `retry_missing_points` (the daily retry) and `geocode_text` (the Explorer's typed Near). The services are
stand-ins; their answers are their own test's."""

from types import SimpleNamespace
from unittest import mock

import pytest
import time_machine

from hub_erp.geolocation import outages, registry, settings
from hub_erp.geolocation.__tests__.frappe_cache import FrappeCache
from hub_erp.geolocation.geocoding import address, lookup
from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.place import Place
from hub_erp.geolocation.types.point import Point
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.shared.types.try_later import TryLater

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


def service_row(name):
	row = mock.MagicMock()
	row.service = name
	row.get.side_effect = lambda field, default=None: {"service": name}.get(field, default)
	row.get_password.return_value = "key"
	return row


class Site:
	"""The parts of Frappe the module uses: one Address, Geolocation Settings, the cache and the merged job."""

	def __init__(self):
		self.saved = {
			"geocode_addresses": 1,
			"address_services": [service_row("First"), service_row("Second")],
		}
		self.address = address_row()
		self.written = {}
		self.cache = FrappeCache()
		self.queued = []
		self.notes = []
		self.places = {"411 Woody Hayes Dr, Columbus, OH, 43210, United States": STADIUM}
		self.calls = []
		# The services that do not answer, and why.
		self.down = {}
		# The calls of a service that fail before it answers again.
		self.blips = {}
		self.addresses = ["Stadium-Shipping", "Zoo-Shipping"]


@pytest.fixture
def site():
	fake = Site()

	def stand_in(name):
		class StandIn(AddressService):
			def geocode(self, text):
				fake.calls.append((name, text))
				if fake.blips.get(name):
					fake.blips[name] -= 1
					raise ServiceError("ReadTimeout", FailureKind.TIMEOUT)
				if name in fake.down:
					raise ServiceError("no answer", fake.down[name])
				if text == "offline":
					raise ServiceError("no network", FailureKind.NO_NETWORK)
				point = fake.places.get(text)
				return place(point) if point else None

		return StandIn

	services = {"First": stand_in("First"), "Second": stand_in("Second")}

	frappe = mock.MagicMock()
	doc = mock.MagicMock()
	doc.get.side_effect = lambda field, default=None: fake.saved.get(field, default)
	frappe.get_cached_doc.return_value = doc
	frappe.get_hooks.return_value = {name: [name] for name in services}
	frappe.get_attr.side_effect = lambda path: services[path]
	frappe.get_all.side_effect = lambda doctype, filters=None, pluck=None: list(fake.addresses)
	frappe.local.lang = "en"
	frappe.db.get_value.side_effect = lambda doctype, name, fields, as_dict=False: (
		fake.address if name == fake.address.name else None
	)
	frappe.db.set_value.side_effect = lambda doctype, name, values, **kw: fake.written.update(values)
	frappe.cache = fake.cache
	frappe._dict = dict

	def run_soon(job, keys, queue, note=""):
		fake.queued.extend(keys)
		fake.notes.append(note)

	with (
		mock.patch.object(address, "frappe", frappe),
		mock.patch.object(settings, "frappe", frappe),
		mock.patch.object(lookup, "frappe", frappe),
		mock.patch.object(settings, "get_url", return_value="https://erp.example.com"),
		mock.patch.object(registry, "frappe", frappe),
		mock.patch.object(outages, "frappe", frappe),
		mock.patch.object(outages, "get_users_with_role", return_value=["admin@example.com"]),
		mock.patch.object(address.merged_jobs, "run_soon", side_effect=run_soon),
		# The quick retry's wait passes at once.
		mock.patch("time.sleep"),
		time_machine.travel(1_800_000_000, tick=False),
	):
		yield fake


def place(point):
	return Place("", "id", "", "", "", "", "", "", "", "", point.lat, point.lng)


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

	assert site.calls == [("First", "411 Woody Hayes Dr, Columbus, OH, 43210, United States")]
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
	assert site.written["latitude"] == 0
	assert site.written["longitude"] == 0


def test_when_the_first_service_does_not_answer_the_next_one_places_the_address(site):
	site.down = {"First": FailureKind.REFUSED_KEY}

	address.geocode_address("Stadium-Shipping", [])

	assert [name for name, _text in site.calls] == ["First", "Second"]
	assert site.written["latitude"] == 40.0016458
	assert site.written["geocode_status"] == "Found"


def test_when_no_service_answers_the_key_fails_so_the_merged_job_tries_again(site):
	site.address = address_row(address_line1="offline", city="", state="", pincode="", country="")

	with pytest.raises(ServiceError):
		address.geocode_address("Stadium-Shipping", [])

	assert site.written == {}


def test_a_call_that_times_out_once_is_made_once_more_so_the_address_is_still_placed(site):
	site.blips = {"First": 1}

	address.geocode_address("Stadium-Shipping", [])

	assert [name for name, _text in site.calls] == ["First", "First"]
	assert site.written["geocode_status"] == "Found"


def test_while_every_service_is_down_the_address_is_left_alone_and_waits_until_one_may_answer(site):
	site.down = {"First": FailureKind.OUT_OF_CREDIT, "Second": FailureKind.OUT_OF_CREDIT}
	with pytest.raises(ServiceError):
		address.geocode_address("Stadium-Shipping", [])
	asked = len(site.calls)

	with pytest.raises(TryLater) as later:
		address.geocode_address("Stadium-Shipping", [])

	assert len(site.calls) == asked
	assert site.written == {}
	assert later.value.seconds == 10 * 60


def test_with_no_service_in_the_table_the_job_does_nothing(site):
	site.saved["address_services"] = []

	address.geocode_address("Stadium-Shipping", [])

	assert site.calls == []
	assert site.written == {}


def test_the_daily_retry_queues_the_addresses_with_its_note(site):
	address.retry_missing_points()

	assert site.queued == ["Stadium-Shipping", "Zoo-Shipping"]
	assert site.notes == ["retry"]


def test_the_daily_retry_does_nothing_with_geocoding_off(site):
	site.saved["geocode_addresses"] = 0

	address.retry_missing_points()

	assert site.queued == []


def test_the_daily_retry_skips_an_address_the_provider_already_could_not_place_for_its_text(site):
	text = address.address_text(site.address)
	site.address = address_row(geocode_status="Not found", geocoded_hash=address.text_hash(text))

	address.geocode_address("Stadium-Shipping", ["retry"])

	assert site.calls == []


def test_the_daily_retry_asks_again_for_an_address_whose_point_was_not_made_for_its_text(site):
	site.address = address_row(geocode_status="Found", geocoded_hash="the hash of an older text")

	address.geocode_address("Stadium-Shipping", ["retry"])

	assert site.written["geocode_status"] == "Found"


def test_geocode_all_still_asks_again_for_an_address_not_found_before(site):
	text = address.address_text(site.address)
	site.address = address_row(geocode_status="Not found", geocoded_hash=address.text_hash(text))

	address.geocode_address("Stadium-Shipping", [])

	assert len(site.calls) == 1


def test_a_typed_near_is_geocoded_once_and_then_read_from_the_cache(site):
	first = lookup.geocode_text("411 Woody Hayes Dr, Columbus, OH, 43210, United States")
	second = lookup.geocode_text("  411 Woody Hayes Dr,  Columbus, OH, 43210, United States ")

	assert first == second == STADIUM
	assert len(site.calls) == 1


def test_a_typed_near_with_no_match_is_none_and_also_cached(site):
	assert lookup.geocode_text("zzzz") is None
	assert lookup.geocode_text("zzzz") is None
	assert site.calls == [("First", "zzzz")]
