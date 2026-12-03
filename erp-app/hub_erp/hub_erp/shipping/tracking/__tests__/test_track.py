# License: MIT
"""`hub_erp.shipping.tracking.api.track`, the one door of the Tracking card and the AI agents, against
docs/erp-app/tracking/index.md: who may ask, which carrier, which provider, the link-only answer, the answer asked each
time and a provider's failure. The provider here is a stand-in; providers/easypost.py has its own tests."""

from datetime import datetime
from typing import ClassVar
from unittest import mock

import pytest

from hub_erp.shipping.tracking import api, carriers, lookup, registry, settings
from hub_erp.shipping.tracking.provider import TrackingProvider
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking import Tracking, TrackingEvent
from hub_erp.shipping.tracking.types.tracking_error import TrackingError

UPS_NUMBER = "1Z999AA10123456784"
UPS_LINK = "https://www.ups.com/track?tracknum=1Z999AA10123456784"
PERSON = "dan@example.com"
AGENT = "hub-ai-guest@erp.invalid"
NOW = datetime(2026, 12, 2, 9, 30)


class Refused(Exception):
	"""The framework's PermissionError."""


class Thrown(Exception):
	"""What `frappe.throw` raises."""


class Row(dict):
	__getattr__ = dict.get


class Stand(TrackingProvider):
	"""A provider that answers what the test sets, and records what it was asked."""

	name = "Stand"
	asked: ClassVar[list] = []
	answer = None

	def track(self, number, carrier):
		Stand.asked.append((number, carrier.key if carrier else None))
		if isinstance(Stand.answer, Exception):
			raise Stand.answer

		return Stand.answer or Tracking(
			tracking_number=number,
			status="in_transit",
			status_text="Departed facility",
			estimated_delivery="2026-12-04",
			events=[
				TrackingEvent(
					time="2026-12-02 06:10:00", place="Louisville, KY, US", description="Departed facility"
				),
				TrackingEvent(time="2026-12-01 18:00:00", place="Austin, TX, US", description="Picked up"),
			],
		)


class Company(Stand):
	"""A second provider, which tracks FedEx parcels only."""

	name = "Company"

	def tracks(self, carrier):
		return carrier is not None and carrier.key == "fedex"


class Free(Stand):
	"""A provider that needs no key."""

	name = "Free"
	needs_key = False


class Table(list):
	"""The Tracking Services table of Tracking Settings; the doc reads it by its field name."""

	def get(self, fieldname):
		return self if fieldname == settings.SERVICES_TABLE else None


class Setting(dict):
	"""A row of that table: `service`, `enabled` and the stored key `api_key`."""

	__getattr__ = dict.get

	def get_password(self, fieldname, raise_exception=True):
		return self[fieldname]


def row(service, key="", enabled=1):
	return Setting(service=service, enabled=enabled, api_key=key)


@pytest.fixture
def site(monkeypatch):
	"""A site where Stand has a key, the person may read Delivery Notes, and nothing is asked yet."""
	monkeypatch.setattr(Stand, "asked", [])
	monkeypatch.setattr(Stand, "answer", None)
	frappe = mock.MagicMock()
	frappe.PermissionError = Refused
	frappe.throw.side_effect = lambda message, **_kwargs: (_ for _ in ()).throw(Thrown(message))
	frappe.session.user = PERSON
	frappe.rights = {("Delivery Note", "read")}
	frappe.has_permission.side_effect = lambda doctype, ptype: (doctype, ptype) in frappe.rights
	frappe.table = Table([row("Stand", "secret-key")])
	frappe.get_cached_doc.side_effect = lambda doctype: frappe.table if doctype == settings.SETTINGS else None
	frappe.providers = {"Stand": ["tests.Stand"], "Company": ["tests.Company"], "Free": ["tests.Free"]}
	frappe.get_hooks.side_effect = lambda key: frappe.providers if key == registry.HOOK else {}
	frappe.get_attr.side_effect = lambda path: {
		"tests.Stand": Stand,
		"tests.Company": Company,
		"tests.Free": Free,
	}[path]
	frappe.notes = []
	frappe.get_all.side_effect = lambda doctype, filters, **_kwargs: [
		Row(note) for note in frappe.notes if note["lr_no"] == filters["lr_no"]
	]
	frappe.suppliers = {}
	frappe.db.get_value.side_effect = lambda doctype, filters, field: frappe.suppliers.get(filters["name"])
	frappe.transporters = {}
	with (
		mock.patch.object(api, "frappe", frappe),
		mock.patch.object(lookup, "frappe", frappe),
		mock.patch.object(carriers, "frappe", frappe),
		mock.patch.object(registry, "frappe", frappe),
		mock.patch.object(settings, "frappe", frappe),
		mock.patch.object(carriers, "hook_settings", return_value=frappe.transporters),
		mock.patch.object(lookup, "now_datetime", return_value=NOW),
	):
		yield frappe


def test_a_person_who_reads_delivery_notes_gets_the_live_status_with_the_carriers_link(site):
	answer = api.track(UPS_NUMBER)

	assert answer["status"] == "in_transit"
	assert answer["estimated_delivery"] == "2026-12-04"
	assert (answer["carrier"], answer["carrier_name"], answer["link"]) == ("ups", "UPS", UPS_LINK)
	assert answer["provider"] == "Stand"
	assert answer["checked_at"] == "2026-12-02 09:30:00"
	assert answer["failure"] is None


def test_the_last_update_is_the_newest_event_when_the_provider_gives_none(site):
	answer = api.track(UPS_NUMBER)

	assert answer["last_update"] == {
		"time": "2026-12-02 06:10:00",
		"place": "Louisville, KY, US",
		"description": "Departed facility",
		"status": "unknown",
	}


def test_with_no_provider_set_up_the_answer_is_the_carriers_link_only_and_nothing_is_asked(site):
	site.table.clear()

	answer = api.track(UPS_NUMBER)

	assert Stand.asked == []
	assert (answer["status"], answer["link"], answer["provider"], answer["events"]) == (
		"unknown",
		UPS_LINK,
		None,
		[],
	)
	assert answer["failure"] is None


def test_a_number_of_no_known_carrier_has_no_carrier_and_no_link(site):
	answer = api.track("ABC123")

	assert (answer["carrier"], answer["link"], answer["status"]) == (None, None, "unknown")
	assert Stand.asked == []


def test_a_provider_that_finds_the_carrier_itself_is_asked_for_a_number_of_no_known_carrier(
	site, monkeypatch
):
	monkeypatch.setattr(Stand, "tracks", lambda self, carrier: True)
	monkeypatch.setattr(
		Stand, "answer", Tracking(tracking_number="ABC123", carrier="fedex", status="delivered")
	)

	answer = api.track("ABC123")

	assert (answer["carrier"], answer["carrier_name"]) == ("fedex", "FedEx")
	assert answer["link"] == "https://www.fedex.com/fedextrack/?trknbr=ABC123"


@pytest.mark.parametrize(
	("carrier", "expected"),
	[
		("FedEx Ground", "fedex"),
		("Federal Express Corporation", "fedex"),
		("usps", "usps"),
		("United States Postal Service", "usps"),
		("DHL Express", "dhl"),
	],
)
def test_the_carrier_the_caller_names_is_used_over_the_numbers_shape(site, carrier, expected):
	api.track(UPS_NUMBER, carrier)

	assert Stand.asked == [(UPS_NUMBER, expected)]


def test_a_transporter_is_read_through_the_companys_carrier_texts(site):
	site.transporters["FedEx"] = "SUP-0007"

	api.track(UPS_NUMBER, "SUP-0007")

	assert Stand.asked == [(UPS_NUMBER, "fedex")]


def test_a_transporter_is_read_through_its_supplier_name(site):
	site.suppliers = {"SUP-0009": "Federal Express"}

	api.track(UPS_NUMBER, "SUP-0009")

	assert Stand.asked == [(UPS_NUMBER, "fedex")]


def test_with_no_carrier_given_the_delivery_notes_transporter_names_it(site):
	site.notes = [{"lr_no": UPS_NUMBER, "transporter": "USPS", "transporter_name": "USPS"}]

	api.track(UPS_NUMBER)

	assert Stand.asked == [(UPS_NUMBER, "usps")]


@pytest.mark.parametrize(
	("number", "expected"),
	[
		("1Z999AA10123456784", "ups"),
		("9400111899223344556677", "usps"),
		("420787019400111899223344556677", "usps"),
		("EC123456789US", "usps"),
		("123456789012", "fedex"),
		("123456789012345", "fedex"),
		("1234567890", "dhl"),
	],
)
def test_with_no_other_clue_the_numbers_shape_names_the_carrier(site, number, expected):
	api.track(number)

	assert Stand.asked == [(number, expected)]


def test_a_number_is_read_as_printed_with_its_spaces_out(site):
	answer = api.track(" 1z999aa1 0123 456784 ")

	assert answer["tracking_number"] == UPS_NUMBER
	assert Stand.asked == [(UPS_NUMBER, "ups")]


@pytest.mark.parametrize("number", ["", "1Z99/9", "1Z" + "9" * 140])
def test_a_text_that_is_not_a_tracking_number_is_refused_before_any_call(site, number):
	with pytest.raises(Thrown, match="A tracking number is letters and digits"):
		api.track(number)

	assert Stand.asked == []


def test_each_call_asks_the_provider_again_so_refresh_right_after_an_open_gets_the_new_status(
	site, monkeypatch
):
	api.track(UPS_NUMBER)
	monkeypatch.setattr(
		Stand, "answer", Tracking(tracking_number=UPS_NUMBER, carrier="ups", status="delivered")
	)

	again = api.track(UPS_NUMBER)

	assert Stand.asked == [(UPS_NUMBER, "ups"), (UPS_NUMBER, "ups")]
	assert again["status"] == "delivered"


def test_a_provider_that_cannot_answer_gives_its_reason_and_the_link(site, monkeypatch):
	monkeypatch.setattr(
		Stand, "answer", TrackingError(FailureCode.NOT_FOUND, "Stand has no parcel with this number yet.")
	)

	answer = api.track(UPS_NUMBER)

	assert answer["failure"] == {"code": "not_found", "message": "Stand has no parcel with this number yet."}
	assert (answer["status"], answer["link"]) == ("unknown", UPS_LINK)


def test_a_providers_own_bug_is_logged_for_the_admins_and_the_caller_gets_a_plain_sentence(site, monkeypatch):
	monkeypatch.setattr(Stand, "answer", KeyError("trackers"))

	answer = api.track(UPS_NUMBER)

	assert answer["failure"] == {
		"code": "bad_answer",
		"message": "Stand gave an answer Hub Core could not read.",
	}
	site.log_error.assert_called_once_with(title="Tracking: Stand failed")


def test_the_providers_are_asked_in_the_order_of_the_table(site):
	site.table[:] = [row("Company", "b"), row("Stand", "a")]
	assert api.track("123456789012")["provider"] == "Company"

	site.table[:] = [row("Stand", "a"), row("Company", "b")]
	assert api.track("123456789012")["provider"] == "Stand"


def test_each_carrier_goes_to_the_first_provider_that_tracks_it(site):
	site.table[:] = [row("Company", "b"), row("Stand", "a")]

	assert api.track("123456789012")["provider"] == "Company"
	assert api.track(UPS_NUMBER)["provider"] == "Stand"


def test_a_row_that_is_off_is_passed_over_for_the_next(site):
	site.table[:] = [row("Company", "b", enabled=0), row("Stand", "a")]

	assert api.track("123456789012")["provider"] == "Stand"


def test_a_row_with_no_key_is_passed_over_for_the_next(site):
	site.table[:] = [row("Company"), row("Stand", "a")]

	assert api.track("123456789012")["provider"] == "Stand"


def test_a_provider_that_needs_no_key_answers_once_it_has_a_row(site):
	site.table[:] = [row("Free")]

	assert api.track(UPS_NUMBER)["provider"] == "Free"


def test_a_row_of_a_provider_no_app_lists_any_more_is_passed_over(site):
	site.table[:] = [row("Gone", "x"), row("Stand", "a")]

	assert api.track(UPS_NUMBER)["provider"] == "Stand"


@pytest.mark.parametrize(
	("user", "rights", "allowed"),
	[
		(PERSON, {("Delivery Note", "read")}, True),
		(PERSON, {("Delivery Note", "tracking_lookup")}, True),
		(PERSON, set(), False),
		(AGENT, {("Delivery Note", "tracking_lookup")}, True),
		# An admin who unticks the agent's right stops it, even when its role reads Delivery Notes.
		(AGENT, {("Delivery Note", "read")}, False),
	],
)
def test_who_may_track(site, user, rights, allowed):
	site.session.user = user
	site.rights = rights

	if allowed:
		assert api.track(UPS_NUMBER)["status"] == "in_transit"
	else:
		with pytest.raises(Refused, match="tracking_lookup"):
			api.track(UPS_NUMBER)

		assert Stand.asked == []
