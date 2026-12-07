# License: MIT
"""FedEx as a tracking provider (`providers/fedex.py`), against a fake FedEx server on this machine that answers with
FedEx's own examples (samples/README.md) and docs/erp-app/tracking/fedex.md: the login and its token, how a track result
reads, and how each refusal reads. No call leaves this machine, and no key is real."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs

import pytest

from hub_erp.shipping.tracking import carriers
from hub_erp.shipping.tracking.providers import easypost
from hub_erp.shipping.tracking.providers import fedex as module
from hub_erp.shipping.tracking.types.failure_code import FailureCode
from hub_erp.shipping.tracking.types.tracking_error import TrackingError

SAMPLES = Path(__file__).parent / "samples"
KEY = "l7-test-api-key"
SECRET = "test-secret-key"
FEDEX = carriers.by_key("fedex")
NUMBER = "123456789012"
TOKEN_PATH = "/oauth/token"
TRACK_PATH = "/track/v1/trackingnumbers"


def sample(name):
	return json.loads((SAMPLES / name).read_text())


def token(value):
	"""FedEx's token example, with a token that fits in a header (the example's own ends in "……")."""
	return {**sample("fedex_token.json"), "access_token": value}


def found(**latest):
	"""FedEx's track example as the answer for a number it knows: the example's `error` taken out, and its latest
	status changed by `latest`."""
	answer = sample("fedex_track.json")
	result = answer["output"]["completeTrackResults"][0]["trackResults"][0]
	del result["error"]
	result["latestStatusDetail"].update(latest)

	return answer


class FakeFedEx:
	"""Answers each login with the next of `logins` and each track call with the next of `tracks`, as (status, body),
	and keeps each call: its path, its Authorization header and its body."""

	def __init__(self):
		self.logins = [(200, token("token-1"))]
		self.tracks = [(200, found())]
		self.calls = []
		fake = self

		class Handler(BaseHTTPRequestHandler):
			def do_POST(self):
				body = self.rfile.read(int(self.headers["Content-Length"] or 0)).decode()
				fake.calls.append((self.path, self.headers.get("Authorization"), body))
				status, answer = (fake.logins if self.path == TOKEN_PATH else fake.tracks).pop(0)
				data = answer.encode() if isinstance(answer, str) else json.dumps(answer).encode()
				self.send_response(status)
				self.send_header("Content-Length", str(len(data)))
				self.end_headers()
				self.wfile.write(data)

			def log_message(self, *_args):
				pass

		self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
		self.url = f"http://127.0.0.1:{self.http.server_port}"

	def paths(self):
		return [path for path, _auth, _body in self.calls]


@pytest.fixture
def fake():
	"""FedEx with keys, on a site in US Central time, whose server is the fake one; `fake.kept` is the cache, each
	token with its seconds to live."""
	server = FakeFedEx()
	thread = threading.Thread(target=server.http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
	thread.start()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "API", server.url),
		mock.patch.object(easypost, "get_system_timezone", return_value="America/Chicago"),
		mock.patch.object(module.FedEx, "key", KEY),
		mock.patch.object(module.FedEx, "secret", SECRET),
		mock.patch.object(module.FedEx, "sandbox", False),
	):
		server.kept = {}
		frappe.cache.set_value.side_effect = lambda key, value, expires_in_sec: server.kept.__setitem__(
			key, (value, expires_in_sec)
		)
		frappe.cache.get_value.side_effect = lambda key: (server.kept.get(key) or (None,))[0]
		yield server
	server.http.shutdown()
	server.http.server_close()


def refused():
	with pytest.raises(TrackingError) as raised:
		module.FedEx().track(NUMBER, FEDEX)

	return raised.value


def test_the_first_call_logs_in_with_the_keys_then_tracks_with_the_token(fake):
	module.FedEx().track(NUMBER, FEDEX)

	(login_path, _, form), (track_path, auth, body) = fake.calls
	assert (login_path, track_path, auth) == (TOKEN_PATH, TRACK_PATH, "Bearer token-1")
	assert parse_qs(form) == {
		"grant_type": ["client_credentials"],
		"client_id": [KEY],
		"client_secret": [SECRET],
	}
	assert json.loads(body) == {
		"includeDetailedScans": True,
		"trackingInfo": [{"trackingNumberInfo": {"trackingNumber": NUMBER}}],
	}


def test_the_token_is_kept_for_its_hour_less_a_minute_and_reused(fake):
	module.FedEx().track(NUMBER, FEDEX)
	fake.tracks = [(200, found())]

	module.FedEx().track(NUMBER, FEDEX)

	assert fake.paths() == [TOKEN_PATH, TRACK_PATH, TRACK_PATH]
	assert fake.calls[2][1] == "Bearer token-1"
	assert list(fake.kept.values()) == [("token-1", 3540)]


def test_a_token_fedex_no_longer_takes_is_replaced_once_and_the_number_asked_again(fake):
	module.FedEx().track(NUMBER, FEDEX)
	fake.logins = [(200, token("token-2"))]
	fake.tracks = [(401, sample("fedex_error_token_expired.json")), (200, found())]

	answer = module.FedEx().track(NUMBER, FEDEX)

	assert fake.paths()[2:] == [TRACK_PATH, TOKEN_PATH, TRACK_PATH]
	assert fake.calls[-1][1] == "Bearer token-2"
	assert answer.status == "in_transit"


def test_the_sandbox_logs_in_again_under_its_own_token(fake, monkeypatch):
	module.FedEx().track(NUMBER, FEDEX)
	# The same fake server under another name.
	monkeypatch.setattr(module, "SANDBOX_API", fake.url.replace("127.0.0.1", "localhost"))
	monkeypatch.setattr(module.FedEx, "sandbox", True)
	fake.logins = [(200, token("token-2"))]
	fake.tracks = [(200, found())]

	module.FedEx().track(NUMBER, FEDEX)

	assert fake.paths() == [TOKEN_PATH, TRACK_PATH, TOKEN_PATH, TRACK_PATH]
	assert len(fake.kept) == 2


def test_fedexs_example_reads_as_hub_cores_answer_with_times_in_the_sites_zone(fake):
	answer = module.FedEx().track(NUMBER, FEDEX)

	assert (answer.carrier, answer.status) == ("fedex", "in_transit")
	assert answer.status_text == "Picked up: Customer not available or business closed"
	# The end of FedEx's estimated window, 2021-10-15T00:00:00-06:00, as the day it names.
	assert answer.estimated_delivery == "2021-10-15"
	# 12:01 at UTC-7 is 13:01 in Chicago (CST, UTC-6).
	assert [event.model_dump() for event in answer.events] == [
		{
			"time": "2018-02-02 13:01:00",
			"place": "SEATTLE, WA, US",
			"description": "Picked Up: Package available for clearance",
			"status": "in_transit",
		}
	]


def test_a_delivered_parcel_is_delivered(fake):
	fake.tracks = [(200, found(code="DL", derivedCode="DL", description="Delivered", ancillaryDetails=[]))]

	answer = module.FedEx().track(NUMBER, FEDEX)

	assert (answer.status, answer.status_text) == ("delivered", "Delivered")


def test_fedexs_estimated_delivery_day_comes_before_its_window(fake):
	answer = found()
	answer["output"]["completeTrackResults"][0]["trackResults"][0]["dateAndTimes"].append(
		{"type": "ESTIMATED_DELIVERY", "dateTime": "2021-10-12T00:00:00-06:00"}
	)
	fake.tracks = [(200, answer)]

	assert module.FedEx().track(NUMBER, FEDEX).estimated_delivery == "2021-10-12"


@pytest.mark.parametrize(
	("code", "expected"),
	[
		("OC", "pre_transit"),
		("PU", "in_transit"),
		("IT", "in_transit"),
		("AR", "in_transit"),
		("HP", "in_transit"),
		("CC", "in_transit"),
		("OD", "out_for_delivery"),
		("RS", "returned"),
		("DE", "exception"),
		("DD", "exception"),
		("SE", "exception"),
		("CD", "exception"),
		("CA", "exception"),
		("A_CODE_FEDEX_ADDS_LATER", "unknown"),
	],
)
def test_each_fedex_status_code_is_one_of_hub_cores(fake, code, expected):
	fake.tracks = [(200, found(code=code, derivedCode=code))]

	assert module.FedEx().track(NUMBER, FEDEX).status == expected


def test_a_number_fedex_does_not_know_is_not_found_with_fedexs_code(fake):
	answer = sample("fedex_track.json")
	answer["output"]["completeTrackResults"][0]["trackResults"][0]["error"]["code"] = (
		"TRACKING.TRACKINGNUMBER.NOTFOUND"
	)
	fake.tracks = [(200, answer)]

	error = refused()

	assert error.code == FailureCode.NOT_FOUND
	assert str(error) == "FedEx has no status for 123456789012 (TRACKING.TRACKINGNUMBER.NOTFOUND)."


def test_keys_fedex_refuses_are_a_refused_key_that_names_fedexs_code_and_never_a_key(fake):
	fake.logins = [(401, sample("fedex_error_not_authorized.json"))]

	error = refused()

	assert error.code == FailureCode.REFUSED_KEY
	assert "NOT.AUTHORIZED.ERROR" in str(error)
	assert KEY not in str(error) and SECRET not in str(error)
	assert fake.paths() == [TOKEN_PATH]
	assert fake.kept == {}


def test_a_new_token_fedex_still_refuses_is_a_refused_key(fake):
	fake.tracks = [(401, sample("fedex_error_token_expired.json"))]

	assert refused().code == FailureCode.REFUSED_KEY


@pytest.mark.parametrize(
	("track", "expected"),
	[
		((403, {"errors": [{"code": "FORBIDDEN.ERROR"}]}), FailureCode.REFUSED_KEY),
		((404, sample("fedex_error_not_found.json")), FailureCode.NOT_FOUND),
		((500, ""), FailureCode.UNAVAILABLE),
		((200, "<html>"), FailureCode.BAD_ANSWER),
		((200, {"output": {"completeTrackResults": []}}), FailureCode.BAD_ANSWER),
	],
)
def test_each_other_track_failure_is_its_own_code(fake, track, expected):
	fake.tracks = [track]

	assert refused().code == expected


def test_too_many_calls_is_rate_limited_once_the_retries_run_out(fake):
	fake.tracks = [(429, ""), (429, ""), (429, "")]

	assert refused().code == FailureCode.RATE_LIMITED


def test_too_many_logins_from_this_server_is_rate_limited(fake):
	fake.logins = [(403, "")]

	assert refused().code == FailureCode.RATE_LIMITED


def test_a_failure_that_passes_is_asked_again_and_the_second_answer_read(fake):
	fake.tracks = [(503, ""), (200, found(code="DL", derivedCode="DL"))]

	assert module.FedEx().track(NUMBER, FEDEX).status == "delivered"
	assert fake.paths() == [TOKEN_PATH, TRACK_PATH, TRACK_PATH]


def test_a_failure_that_keeps_on_is_unavailable(fake):
	fake.tracks = [(503, ""), (503, ""), (503, "")]

	assert refused().code == FailureCode.UNAVAILABLE


def test_no_server_is_unavailable(fake, monkeypatch):
	monkeypatch.setattr(module, "API", "http://127.0.0.1:1")

	assert refused().code == FailureCode.UNAVAILABLE


def test_it_tracks_fedex_numbers_only():
	tracks = module.FedEx().tracks

	assert [tracks(carriers.by_key(key)) for key in ("fedex", "usps", "ups", "dhl")] == [
		True,
		False,
		False,
		False,
	]
	assert tracks(None) is False
