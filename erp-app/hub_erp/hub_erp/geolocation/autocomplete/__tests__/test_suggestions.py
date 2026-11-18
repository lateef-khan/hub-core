# License: MIT
"""The seams of the suggestions: `suggest` and `pick` (the calls of the shared helper in the Desk and the shop), Frappe's own
"New Address" search (`frappe_search.autocomplete`), and the fallback order behind them (`registry.ask_in_order`, with the
outage record of outages.py).

The services are stand-ins that answer with places already in the one shape; the services' own answers are
test_providers.py's. The outage record is the captain's example: "Geoapify is out of credit, LocationIQ is in use", as the values a
Notification of the admins reads."""

import json
from types import SimpleNamespace
from unittest import mock

import pytest
import time_machine

from hub_erp.geolocation import outages, places, registry, settings
from hub_erp.geolocation.__tests__.frappe_cache import FrappeCache
from hub_erp.geolocation.autocomplete import frappe_search, suggestions
from hub_erp.geolocation.service import AddressService
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.place import Place
from hub_erp.geolocation.types.service_error import ServiceError
from hub_erp.state_list import lookup

START = 1_800_000_000

TACOMA = Place(
	service="",
	id="5194bd",
	label="1313 Broadway, Tacoma, WA 98402, United States of America",
	line1="1313 Broadway",
	city="Tacoma",
	county="Pierce County",
	state="Washington",
	postcode="98402",
	country="United States of America",
	country_code="us",
	lat=47.25094496732003,
	lng=-122.43941302945888,
)


NOTHING = {"enabled": True, "answered": False, "places": [], "credit": None, "osm": False}


class Row(SimpleNamespace):
	"""A row of the Address services table."""

	def get(self, field, default=None):
		return getattr(self, field, default)

	def get_password(self, field, raise_exception=True):
		return "key"


def service_row(name):
	return Row(service=name, show_credit=1)


@pytest.fixture
def site():
	fake = SimpleNamespace(
		saved={
			"enable_address_autocompletion": 1,
			"address_services": [service_row("Geoapify"), service_row("LocationIQ")],
		},
		calls=[],
		# name: the error the service raises.
		failing={},
		alerts=[],
		cache=FrappeCache(),
		looked_up={},
	)

	def stand_in(name, attribution):
		class StandIn(AddressService):
			def suggest(self, text):
				fake.calls.append(name)
				if name in fake.failing:
					raise fake.failing[name]
				return [TACOMA] if text.startswith("1313") else []

			def pick(self, id):
				return fake.looked_up.get(id)

		StandIn.attribution = attribution
		StandIn.attribution_url = f"https://{name.lower()}.example"
		StandIn.osm_data = True
		return StandIn

	services = {
		"Geoapify": stand_in("Geoapify", "Powered by Geoapify"),
		"LocationIQ": stand_in("LocationIQ", "Search by LocationIQ.com"),
	}

	frappe = mock.MagicMock()
	doc = mock.MagicMock()
	doc.get.side_effect = lambda field, default=None: fake.saved.get(field, default)
	frappe.get_cached_doc.return_value = doc
	frappe.get_hooks.return_value = {name: [name] for name in services}
	frappe.get_attr.side_effect = lambda path: services[path]
	frappe.cache = fake.cache
	frappe._dict = dict
	frappe.db.get_value.side_effect = lambda doctype, filters, field, cache=False: (
		"United States" if filters == {"code": "us"} else None
	)
	# Hub Core's list of states and provinces, with the real ISO 3166-2 row of the state the services answer with.
	frappe.get_all.side_effect = lambda doctype, **kwargs: [("US-WA", "Washington")]
	with (
		mock.patch.object(settings, "frappe", frappe),
		mock.patch.object(lookup, "frappe", frappe),
		mock.patch.object(settings, "get_url", return_value="https://erp.example.com"),
		mock.patch.object(registry, "frappe", frappe),
		mock.patch.object(outages, "frappe", frappe),
		mock.patch.object(suggestions, "frappe", frappe),
		mock.patch.object(places, "frappe", frappe),
		time_machine.travel(START, tick=False) as clock,
	):
		# The worker: the queued job runs at once, and the Integration Request it makes is kept.
		frappe.enqueue.side_effect = lambda method, enqueue_after_commit, **job: outages.record_outage(**job)
		frappe.get_doc.side_effect = lambda values: SimpleNamespace(
			insert=lambda **kwargs: fake.alerts.append(values)
		)
		fake.clock = clock
		yield fake


def told(site):
	"""What each outage record says: why the service failed, and the service in use now ("" when none is left)."""
	return [(request["request_description"], request["standby_service"]) for request in site.alerts]


def test_typing_gives_the_first_services_cleaned_suggestions_and_its_credit_line(site):
	found = suggestions.suggest("1313 Broad")

	assert found == {
		"enabled": True,
		"answered": True,
		"places": [
			{"id": "Geoapify|5194bd", "main": "1313 Broadway", "sub": "Tacoma, WA 98402, United States"}
		],
		"credit": {"text": "Powered by Geoapify", "url": "https://geoapify.example"},
		"osm": True,
	}
	assert site.calls == ["Geoapify"]


def test_a_service_whose_credit_switch_is_off_is_not_named_but_openstreetmap_still_is(site):
	site.saved["address_services"][0].show_credit = 0

	found = suggestions.suggest("1313 Broad")

	assert (found["credit"], found["osm"]) == (None, True)


def test_a_pick_fills_the_address_fields_from_the_kept_suggestion_with_no_second_call(site):
	[row] = suggestions.suggest("1313 Broad")["places"]

	assert suggestions.pick(row["id"]) == {
		"address_line1": "1313 Broadway",
		"city": "Tacoma",
		"county": "Pierce County",
		"state": "WA",
		"pincode": "98402",
		"country": "United States",
	}
	assert site.calls == ["Geoapify"]


def test_a_pick_of_a_street_with_no_house_number_keeps_the_number_the_person_typed(site):
	# OpenStreetMap knows the street but not the building, so the service gives the street alone.
	site.looked_up["W1"] = Place(
		service="",
		id="W1",
		label="Woody Hayes Drive, Columbus, OH 43210, United States of America",
		line1="Woody Hayes Drive",
		city="Columbus",
		county="Franklin County",
		state="Ohio",
		postcode="43210",
		country="United States of America",
		country_code="us",
		lat=None,
		lng=None,
	)

	picked = suggestions.pick("LocationIQ|W1", "411 Woody Hayes Dr")

	assert picked["address_line1"] == "411 Woody Hayes Dr"


def test_a_pick_whose_suggestion_is_gone_asks_its_own_service_to_look_it_up(site):
	site.looked_up["W50637691"] = TACOMA

	assert suggestions.pick("LocationIQ|W50637691")["city"] == "Tacoma"


def test_a_pick_nobody_can_find_gives_nothing_and_the_box_keeps_its_text(site):
	assert suggestions.pick("Geoapify|gone") is None


@pytest.mark.parametrize("text", ["13", "x" * 201, "   "])
def test_a_text_too_short_or_too_long_asks_no_service(site, text):
	assert suggestions.suggest(text) == NOTHING
	assert site.calls == []


def test_with_autocompletion_off_there_are_no_suggestions_and_the_page_is_told_to_stop_asking(site):
	site.saved["enable_address_autocompletion"] = 0

	assert suggestions.suggest("1313 Broad") == {**NOTHING, "enabled": False}
	assert site.calls == []


def test_a_service_out_of_credit_hands_the_text_to_the_next_one_and_one_outage_is_recorded(site):
	site.failing["Geoapify"] = ServiceError("HTTP 402", FailureKind.OUT_OF_CREDIT)

	found = suggestions.suggest("1313 Broad")

	assert found["places"][0]["id"] == "LocationIQ|5194bd"
	assert found["credit"]["text"] == "Search by LocationIQ.com"
	assert site.alerts == [
		{
			"doctype": "Integration Request",
			"integration_request_service": "Geoapify",
			"request_description": "Geoapify is out of credit.",
			"standby_service": "LocationIQ",
			"error": "HTTP 402",
			"status": "Failed",
			"reference_doctype": "Geolocation Settings",
			"reference_docname": "Geolocation Settings",
		}
	]


def test_a_service_marked_down_is_passed_over_and_no_second_alert_comes(site):
	site.failing["Geoapify"] = ServiceError("HTTP 429", FailureKind.RATE_LIMIT)

	suggestions.suggest("1313 Broad")
	suggestions.suggest("1313 Broadw")
	suggestions.suggest("1313 Broadwa")

	assert site.calls == ["Geoapify", "LocationIQ", "LocationIQ", "LocationIQ"]
	assert len(site.alerts) == 1


def test_a_service_is_passed_over_for_10_minutes_and_then_asked_again_with_no_second_alert(site):
	site.failing["Geoapify"] = ServiceError("HTTP 402", FailureKind.OUT_OF_CREDIT)
	suggestions.suggest("1313 Broad")

	site.clock.shift(10 * 60 - 1)
	suggestions.suggest("1313 Broad")
	site.clock.shift(1)
	suggestions.suggest("1313 Broad")

	assert site.calls == ["Geoapify", "LocationIQ", "LocationIQ", "Geoapify", "LocationIQ"]
	assert len(site.alerts) == 1


def test_one_call_that_times_out_is_not_an_outage(site):
	site.failing["Geoapify"] = ServiceError("ReadTimeout", FailureKind.TIMEOUT)
	suggestions.suggest("1313 Broad")
	del site.failing["Geoapify"]

	found = suggestions.suggest("1313 Broad")

	assert site.calls == ["Geoapify", "LocationIQ", "Geoapify"]
	assert found["places"][0]["id"] == "Geoapify|5194bd"
	assert site.alerts == []


def test_a_service_that_keeps_timing_out_is_passed_over_and_the_alert_says_it_did_not_answer_in_time(site):
	site.failing["Geoapify"] = ServiceError("ReadTimeout", FailureKind.TIMEOUT)

	for _ in range(4):
		suggestions.suggest("1313 Broad")

	assert site.calls.count("Geoapify") == 3
	assert told(site) == [("Geoapify did not answer in time.", "LocationIQ")]


def test_an_error_that_is_not_the_services_goes_to_the_caller_and_does_not_open_the_breaker(site):
	site.failing["Geoapify"] = ValueError("could not convert string to float: 'n/a'")
	for _ in range(3):
		with pytest.raises(ValueError):
			suggestions.suggest("1313 Broad")

	del site.failing["Geoapify"]
	found = suggestions.suggest("1313 Broad")

	assert found["places"][0]["id"] == "Geoapify|5194bd"
	assert site.alerts == []


def test_a_service_that_answers_again_gets_a_new_alert_at_its_next_outage(site):
	site.failing["Geoapify"] = ServiceError("HTTP 401", FailureKind.REFUSED_KEY)
	suggestions.suggest("1313 Broad")

	# Its time is up, and it answers.
	site.clock.shift(10 * 60)
	del site.failing["Geoapify"]
	suggestions.suggest("1313 Broad")

	site.failing["Geoapify"] = ServiceError("HTTP 401", FailureKind.REFUSED_KEY)
	suggestions.suggest("1313 Broad")

	assert told(site) == [
		("Geoapify refused its API key.", "LocationIQ"),
		("Geoapify refused its API key.", "LocationIQ"),
	]


def test_when_every_service_fails_the_box_is_a_plain_text_box_and_each_outage_is_recorded(site):
	site.failing["Geoapify"] = ServiceError("HTTP 402", FailureKind.OUT_OF_CREDIT)
	site.failing["LocationIQ"] = ServiceError("HTTP 401", FailureKind.REFUSED_KEY)

	assert suggestions.suggest("1313 Broad") == NOTHING
	assert told(site) == [
		("Geoapify is out of credit.", "LocationIQ"),
		("LocationIQ refused its API key.", ""),
	]


def test_with_no_service_in_the_table_there_are_no_suggestions(site):
	site.saved["address_services"] = []

	assert suggestions.suggest("1313 Broad") == NOTHING


def test_frappes_new_address_search_gets_hub_erps_suggestions_in_its_own_shape(site):
	# Frappe's dialog reads `value` as the JSON of the Address fields it saves (AddressAutocompleteDialog).
	found = frappe_search.autocomplete("1313 Broad")

	assert found == [
		{
			"label": "1313 Broadway, Tacoma, WA 98402, United States",
			"value": json.dumps(
				{
					"address_line1": "1313 Broadway",
					"city": "Tacoma",
					"county": "Pierce County",
					"state": "WA",
					"pincode": "98402",
					"country": "United States",
				}
			),
		}
	]
