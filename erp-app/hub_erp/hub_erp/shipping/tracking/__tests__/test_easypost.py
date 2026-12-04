# License: MIT
"""EasyPost as a tracking provider (`providers/easypost.py`), against EasyPost's own sample answers (samples/README.md)
and docs/erp-app/tracking/easypost.md: which call is made, how a tracker reads, and how each refusal reads. No call
leaves the test: `requests.Session.request` is a stand-in."""

import copy
import json
from pathlib import Path
from unittest import mock

import pytest
import requests

from hub_erp.shipping.tracking import carriers
from hub_erp.shipping.tracking.providers import easypost as module
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking_error import TrackingError

SAMPLES = Path(__file__).parent / "samples"
TRACKER = json.loads((SAMPLES / "tracker.json").read_text())
KEY = "EZTK-secret-key"
USPS = carriers.by_key("usps")
NUMBER = "EZ1000000001"
TRACKER_ID = "trk_9135862729734d96ad2f9ed0f0565a27"


class Answer:
	"""What `requests` gives back: a status and a body."""

	def __init__(self, status, body):
		self.status_code = status
		self.body = body

	def json(self):
		if isinstance(self.body, str):
			raise requests.JSONDecodeError("Expecting value", self.body, 0)

		return copy.deepcopy(self.body)


def sample(name):
	return json.loads((SAMPLES / name).read_text())


@pytest.fixture
def easypost():
	"""EasyPost with a key, on a site in US Central time, that answers each call with the next of `site.answers`."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(requests.Session, "request") as request,
		mock.patch.object(module, "get_system_timezone", return_value="America/Chicago"),
		mock.patch.object(module.EasyPost, "key", KEY),
	):
		kept = {}
		frappe.cache.get_value.side_effect = kept.get
		frappe.cache.set_value.side_effect = lambda key, value, expires_in_sec: kept.__setitem__(key, value)
		frappe.kept = kept
		frappe.answers = [Answer(200, TRACKER)]
		request.side_effect = lambda *_args, **_kwargs: frappe.answers.pop(0)
		frappe.request = request
		yield frappe


def calls(site):
	return [(call.args[0], call.args[1]) for call in site.request.call_args_list]


def test_a_number_never_seen_makes_one_tracker_with_its_carrier_and_the_key(easypost):
	module.EasyPost().track(NUMBER, USPS)

	easypost.request.assert_called_once_with(
		"POST",
		"https://api.easypost.com/v2/trackers",
		json={"tracker": {"tracking_code": NUMBER, "carrier": "USPS"}},
		auth=(KEY, ""),
		timeout=10,
	)


def test_a_number_seen_before_is_read_by_its_tracker_id_which_bills_nothing(easypost):
	module.EasyPost().track(NUMBER, USPS)
	easypost.answers = [Answer(200, TRACKER)]

	module.EasyPost().track(NUMBER, USPS)

	assert calls(easypost) == [
		("POST", "https://api.easypost.com/v2/trackers"),
		("GET", f"https://api.easypost.com/v2/trackers/{TRACKER_ID}"),
	]


def test_a_tracker_easypost_no_longer_has_is_made_again(easypost):
	easypost.kept[f"{module.TRACKER_ID_PREFIX}:USPS:{NUMBER}"] = "trk_gone"
	easypost.answers = [Answer(404, sample("error_parameter_required.json")), Answer(200, TRACKER)]

	answer = module.EasyPost().track(NUMBER, USPS)

	assert [method for method, _url in calls(easypost)] == ["GET", "POST"]
	assert answer.status == "pre_transit"
	assert easypost.kept[f"{module.TRACKER_ID_PREFIX}:USPS:{NUMBER}"] == TRACKER_ID


def test_the_sample_tracker_reads_as_hub_cores_answer_with_times_in_the_sites_zone(easypost):
	answer = module.EasyPost().track(NUMBER, USPS)

	assert (answer.carrier, answer.status, answer.status_text) == (
		"usps",
		"pre_transit",
		"Shipping Label Created",
	)
	# 20:40:17 UTC on 9 May 2025 is 15:40:17 in Chicago (CDT, UTC-5).
	assert answer.estimated_delivery == "2025-05-09 15:40:17"
	assert [event.model_dump() for event in answer.events] == [
		{
			"time": "2025-04-10 04:17:17",
			"place": "HOUSTON, TX",
			"description": "Shipping Label Created",
			"status": "pre_transit",
		},
		{
			"time": "2025-04-09 15:40:17",
			"place": None,
			"description": "Pre-Shipment Info Sent to USPS",
			"status": "pre_transit",
		},
	]
	assert answer.link == "https://track.easypost.com/djE6dHJrXzkxMzU4NjI3Mjk3MzRkOTZhZDJmOWVkMGYwNTY1YTI3"


def test_the_carriers_own_delivery_day_comes_before_easyposts_estimate(easypost):
	tracker = copy.deepcopy(TRACKER)
	tracker["carrier_detail"]["est_delivery_date_local"] = "2025-05-12"
	easypost.answers = [Answer(200, tracker)]

	assert module.EasyPost().track(NUMBER, USPS).estimated_delivery == "2025-05-12"


@pytest.mark.parametrize(
	("status", "expected"),
	[
		("pre_transit", "pre_transit"),
		("in_transit", "in_transit"),
		("out_for_delivery", "out_for_delivery"),
		("available_for_pickup", "in_transit"),
		("delivered", "delivered"),
		("return_to_sender", "returned"),
		("failure", "exception"),
		("cancelled", "exception"),
		("error", "unknown"),
		("unknown", "unknown"),
		("a_status_easypost_adds_later", "unknown"),
	],
)
def test_each_easypost_status_is_one_of_hub_cores(easypost, status, expected):
	easypost.answers = [Answer(200, {**TRACKER, "status": status})]

	assert module.EasyPost().track(NUMBER, USPS).status == expected


def test_a_refused_key_names_easyposts_code_and_never_the_key(easypost):
	easypost.answers = [Answer(403, sample("error_inactive_key.json"))]

	with pytest.raises(TrackingError) as refused:
		module.EasyPost().track(NUMBER, USPS)

	assert refused.value.code == FailureCode.REFUSED_KEY
	assert "APIKEY.INACTIVE" in str(refused.value)
	assert KEY not in str(refused.value)


def test_a_number_easypost_refuses_is_not_found_with_easyposts_code(easypost):
	easypost.answers = [Answer(422, sample("error_parameter_required.json"))]

	with pytest.raises(TrackingError) as refused:
		module.EasyPost().track(NUMBER, USPS)

	assert refused.value.code == FailureCode.NOT_FOUND
	assert (
		str(refused.value)
		== "EasyPost does not know EZ1000000001 as a USPS tracking number (PARAMETER.REQUIRED)."
	)


@pytest.mark.parametrize(
	("answer", "expected"),
	[
		(Answer(402, {"error": {"code": "PAYMENT_REQUIRED"}}), FailureCode.NOT_SET_UP),
		(Answer(422, {"error": {"code": "TRACKER.NO_CARRIER_ACCOUNT"}}), FailureCode.NOT_SET_UP),
		(Answer(429, ""), FailureCode.RATE_LIMITED),
		(Answer(503, ""), FailureCode.UNAVAILABLE),
		(Answer(200, "<html>"), FailureCode.BAD_ANSWER),
		(Answer(200, {"status": "delivered"}), FailureCode.BAD_ANSWER),
	],
)
def test_each_other_failure_is_its_own_code(easypost, answer, expected):
	easypost.answers = [answer]

	with pytest.raises(TrackingError) as refused:
		module.EasyPost().track(NUMBER, USPS)

	assert refused.value.code == expected


def test_no_answer_in_ten_seconds_is_unavailable(easypost):
	easypost.request.side_effect = requests.Timeout("read timed out")

	with pytest.raises(TrackingError) as refused:
		module.EasyPost().track(NUMBER, USPS)

	assert refused.value.code == FailureCode.UNAVAILABLE


def test_it_tracks_the_four_carriers_it_has_a_text_for_and_never_guesses_one():
	tracks = module.EasyPost().tracks

	assert [tracks(carriers.by_key(key)) for key in ("usps", "ups", "fedex", "dhl")] == [
		True,
		True,
		True,
		True,
	]
	assert tracks(None) is False
