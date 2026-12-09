import json
from datetime import UTC, datetime
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest

from hub_erp.traces import api, live, monitor_log, outside_log
from hub_erp.traces.bucket import DayFiles
from hub_erp.traces.monitor_log import SHIPPED

SITE = "erp.acme.test"
OTHER = "shop.acme.test"
BUCKET = "acme-erp"
NIGHT = datetime(2026, 12, 3, 0, 5, tzinfo=UTC)


class Refused(Exception):
	"""What `frappe.throw` raises in these tests."""


class FakeS3:
	"""The boto3 S3 calls the day links make, on a dict of keys. A listing comes `page_size` keys at a time."""

	def __init__(self, keys=(), page_size=1000):
		self.keys = sorted(keys)
		self.page_size = page_size
		self.fail = False

	def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):
		if self.fail:
			raise ConnectionError("the bucket at https://secret-endpoint.test is down")
		match = [key for key in self.keys if key.startswith(Prefix)]
		start = int(ContinuationToken or 0)
		page = match[start : start + self.page_size]
		more = start + self.page_size < len(match)
		return {
			"Contents": [{"Key": key, "ETag": f'"etag-of-{key[-18:-8]}"', "Size": len(key)} for key in page],
			**({"IsTruncated": True, "NextContinuationToken": str(start + self.page_size)} if more else {}),
		}

	def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
		return f"https://s3.acme.test/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=abc"


def _key(day, site=SITE):
	return f"traces/v3/{site}/{day[:4]}/{day}.parquet"


class FakePage:
	"""The framework's `Page.is_permitted` (frappe/core/doctype/page/page.py): the page is open to a user who has a role
	in its Has Role rows or in a Custom Role of the page (Role Permission for Page and Report), or to everyone when it
	has none."""

	def __init__(self, roles, user_roles, custom_roles=()):
		self.roles = roles
		self.user_roles = user_roles
		self.custom_roles = list(custom_roles)

	def is_permitted(self):
		allowed = [*self.roles, *self.custom_roles]
		return not allowed or bool(set(allowed) & set(self.user_roles))


@pytest.fixture
def frappe():
	with mock.patch.object(api, "frappe") as frappe:
		frappe.local.site = SITE
		page = FakePage(["System Manager"], ["Desk User", "System Manager"])
		frappe.get_doc.side_effect = lambda doctype, name: (
			page if (doctype, name) == ("Page", "traces") else None
		)
		frappe.page = page
		frappe.throw.side_effect = Refused
		frappe.PermissionError = PermissionError
		yield frappe


@pytest.fixture
def bucket(frappe):
	s3 = FakeS3()
	with mock.patch.object(api, "site_day_files", side_effect=lambda: DayFiles(s3, BUCKET, SITE)):
		yield s3


def test_a_day_link_is_a_300_second_get_link_with_the_files_version_tag_for_each_day_in_the_range(bucket):
	bucket.keys = sorted(
		[
			_key("2026-11-30"),
			_key("2026-12-01"),
			_key("2026-12-03"),
			_key("2026-12-04"),
			_key("2026-12-01", OTHER),
		]
	)

	reply = api.get_day_links("2026-12-01", "2026-12-03")

	assert [row["day"] for row in reply["days"]] == ["2026-12-01", "2026-12-03"]
	assert reply["has_bucket"] is True
	assert reply["next_from"] is None
	first = reply["days"][0]
	assert (first["etag"], first["size"]) == ("etag-of-2026-12-01", len(_key("2026-12-01")))
	assert urlparse(first["url"]).path == f"/{BUCKET}/{_key('2026-12-01')}"
	assert parse_qs(urlparse(first["url"]).query)["X-Amz-Expires"] == ["300"]
	assert set(first) == {"day", "url", "etag", "size"}


def test_a_range_across_a_year_end_lists_both_years_and_follows_the_listing_pages(bucket):
	bucket.page_size = 1
	bucket.keys = sorted([_key("2026-12-31"), _key("2027-01-01"), _key("2027-01-02"), _key("2027-01-05")])

	reply = api.get_day_links("2026-12-30", "2027-01-02")

	assert [row["day"] for row in reply["days"]] == ["2026-12-31", "2027-01-01", "2027-01-02"]


def test_a_site_with_no_bucket_gets_an_empty_list_and_a_flag_that_says_so(frappe):
	with mock.patch.object(api, "site_day_files", return_value=None):
		assert api.get_day_links("2026-12-01", "2026-12-03") == {
			"has_bucket": False,
			"days": [],
			"next_from": None,
		}


@pytest.mark.parametrize(
	("first", "last"),
	[
		("2026-12-03", "2026-12-01"),
		("last week", "2026-12-01"),
		("2026-12-01", None),
		("20261201", "2026-12-03"),
		("2026-W49-1", "2026-12-03"),
	],
)
def test_a_range_backwards_or_not_dates_is_refused(first, last, bucket):
	with pytest.raises(Refused):
		api.get_day_links(first, last)


def test_a_range_of_92_days_is_one_chunk(bucket):
	assert api.get_day_links("2026-01-01", "2026-04-02")["next_from"] is None


def test_a_longer_range_comes_in_chunks_of_92_days_that_follow_on_and_cover_every_file(bucket):
	bucket.keys = sorted(_key(day) for day in ("2026-01-01", "2026-04-02", "2026-04-03", "2026-12-31"))
	asked, found, start = [], [], "2026-01-01"

	while start:
		reply = api.get_day_links(start, "2026-12-31")
		asked.append(start)
		found += [row["day"] for row in reply["days"]]
		start = reply["next_from"]

	assert asked[:3] == ["2026-01-01", "2026-04-03", "2026-07-04"]
	assert found == ["2026-01-01", "2026-04-02", "2026-04-03", "2026-12-31"]


def test_a_range_to_the_end_of_time_is_still_a_chunk_that_ends(bucket):
	assert api.get_day_links("9999-12-01", "9999-12-31")["next_from"] is None
	assert api.get_day_links("0001-01-01", "9999-12-31")["next_from"] == "0001-04-03"


def test_a_bucket_that_fails_is_refused_with_no_secret_in_the_message_or_the_log(bucket, frappe, caplog):
	bucket.fail = True

	with pytest.raises(Refused), caplog.at_level("DEBUG"):
		api.get_day_links("2026-12-01", "2026-12-03")

	shown = frappe.throw.call_args.args[0] + caplog.text
	assert "secret-endpoint" not in shown
	assert "traces/" not in shown


def _ask(method):
	return getattr(api, method)(*(("2026-12-01", "2026-12-03") if method == "get_day_links" else ()))


@pytest.mark.parametrize("method", ["get_day_links", "get_live_events"])
def test_a_role_without_the_page_is_refused(method, bucket, frappe):
	frappe.page.user_roles = ["Desk User", "Stock Manager"]
	frappe.throw.side_effect = PermissionError

	with pytest.raises(PermissionError):
		_ask(method)


@pytest.mark.parametrize("method", ["get_day_links", "get_live_events"])
def test_a_role_a_company_adds_to_the_page_as_a_custom_role_may_ask(method, bucket, frappe):
	frappe.page.user_roles = ["Desk User", "Stock Manager"]
	frappe.page.custom_roles = ["Stock Manager"]

	assert _ask(method)


def _job(uuid, timestamp, site=SITE, **changes):
	"""A job line as the framework's monitor (v16.54.0) writes it."""
	line = {
		"duration": 1500000,
		"job": {"method": "hub_erp.service.coverage.restamp_all", "scheduled": True, "wait": 4200},
		"site": site,
		"timestamp": timestamp,
		"transaction_type": "job",
		"uuid": uuid,
	}
	line.update(changes)
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


def _request(uuid, timestamp, site=SITE, auth="session"):
	"""A request line as the same monitor writes it: it holds the visitor's IP address. `auth` is how the caller signed
	in, as Hub Core's `before_request` hook adds it; a Desk click has `session`."""
	line = {
		"hub_core_auth": auth,
		"duration": 8000,
		"request": {"ip": "203.0.113.7", "method": "GET", "path": "/api/method/ping", "status_code": 200},
		"site": site,
		"timestamp": timestamp,
		"transaction_type": "request",
		"uuid": uuid,
	}
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


SHIPPED_JOB = _job("11111111-1111-4111-8111-111111111111", "2026-12-01 23:00:00+00:00")
WAITING_JOB = _job(
	"22222222-2222-4222-8222-222222222222", "2026-12-02 08:00:00+00:00", exception="ValidationError"
)
NOT_SHIPPED_DAY = _job("33333333-3333-4333-8333-333333333333", "2026-12-02 09:00:00+00:00")
OTHER_SITE_JOB = _job("44444444-4444-4444-8444-444444444444", "2026-12-02 10:00:00+00:00", site=OTHER)
TODAY_JOB = _job("55555555-5555-4555-8555-555555555555", "2026-12-03 00:01:00+00:00")
TODAY_REQUEST = _request("66666666-6666-4666-8666-666666666666", "2026-12-03 00:02:00+00:00")
TODAY_API_CALL = _request("77777777-7777-4777-8777-777777777777", "2026-12-03 00:03:00+00:00", auth="bearer")


@pytest.fixture
def log(tmp_path, frappe):
	"""The live monitor log; the closed ones go to `traces/` next to it."""
	path = tmp_path / "monitor.json.log"
	with (
		mock.patch.object(monitor_log, "log_file", return_value=str(path)),
		mock.patch.object(monitor_log, "frappe"),
	):
		yield path


def _close(path, *lines, minute=5):
	"""Writes `lines` to the live file, as the framework's flush does, and rotates it at `minute` past midnight."""
	path.write_text("".join(line + "\n" for line in lines))
	return monitor_log.rotate(NIGHT.replace(minute=minute))


def _runs(reply):
	"""The trace id (the job line's uuid, as hex) of each root span in the reply, in order."""
	return [
		span["traceId"]
		for request in reply["requests"]
		for resource_spans in request["resourceSpans"]
		for scope_spans in resource_spans["scopeSpans"]
		for span in scope_spans["spans"]
		if "parentSpanId" not in span
	]


def _hex(job_line):
	return json.loads(job_line)["uuid"].replace("-", "")


def test_live_events_are_this_sites_runs_and_api_calls_not_yet_shipped_oldest_first_and_never_a_desk_click(
	log,
):
	_close(log, SHIPPED_JOB).record(SITE, SHIPPED)
	_close(log, WAITING_JOB, OTHER_SITE_JOB, TODAY_REQUEST, minute=6)
	log.write_text("".join(line + "\n" for line in (TODAY_JOB, TODAY_REQUEST, TODAY_API_CALL)))

	reply = api.get_live_events()

	assert _runs(reply)[:2] == [_hex(WAITING_JOB), _hex(TODAY_JOB)]
	(call,) = _runs(reply)[2:]
	assert call not in {_hex(TODAY_API_CALL), _hex(TODAY_REQUEST)}
	assert reply["truncated"] is False
	assert "203.0.113.7" not in json.dumps(reply)


def test_a_closed_file_recorded_with_no_bucket_is_not_shipped_so_its_runs_are_live(log):
	_close(log, WAITING_JOB).record(SITE, monitor_log.NO_BUCKET)

	assert _runs(api.get_live_events()) == [_hex(WAITING_JOB)]


def test_a_line_in_both_the_live_log_and_a_closed_file_is_sent_once(log):
	_close(log, WAITING_JOB)
	log.write_text(WAITING_JOB + "\n" + TODAY_JOB + "\n")

	assert _runs(api.get_live_events()) == [_hex(WAITING_JOB), _hex(TODAY_JOB)]


def test_with_no_log_at_all_there_is_nothing_live(log):
	assert api.get_live_events() == {"requests": [], "truncated": False}


def test_a_reply_past_the_cap_stops_with_the_runs_that_fit_and_says_it_is_truncated(log):
	log.write_text("".join(line + "\n" for line in (WAITING_JOB, NOT_SHIPPED_DAY, TODAY_JOB)))
	one_run = len(json.dumps(api.get_live_events()["requests"][0], separators=(",", ":")))

	with mock.patch.object(live, "MAX_BYTES", one_run * 2 + 10):
		reply = api.get_live_events()

	assert _runs(reply) == [_hex(WAITING_JOB), _hex(NOT_SHIPPED_DAY)]
	assert reply["truncated"] is True


def _outside_request(*span_ids, start=1796256000000000000):
	"""A cleaned request as the receive method writes it (outside.py)."""
	spans = [
		{
			"traceId": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
			"spanId": span_id,
			"parentSpanId": "5555555555555555",
			"name": "process order",
			"kind": 5,
			"startTimeUnixNano": str(start),
			"endTimeUnixNano": str(start + 1000),
			"attributes": [],
			"status": {},
		}
		for span_id in span_ids
	]
	return {
		"resourceSpans": [
			{"resource": {"attributes": []}, "scopeSpans": [{"scope": {"name": "orders"}, "spans": spans}]}
		]
	}


def _span_ids(reply):
	return [
		span["spanId"]
		for request in reply["requests"]
		for resource_spans in request["resourceSpans"]
		for scope_spans in resource_spans["scopeSpans"]
		for span in scope_spans["spans"]
	]


def test_outside_spans_not_shipped_yet_come_after_the_runs_each_span_once(log):
	log.write_text(TODAY_JOB + "\n")
	with mock.patch.object(outside_log, "log_file", return_value=str(log)):
		outside_log.append(SITE, json.dumps(_outside_request("4444444444444444")))
		outside_log.rotate(SITE, NIGHT)
		outside_log.append(SITE, json.dumps(_outside_request("4444444444444444", "6666666666666666")))

		reply = api.get_live_events()

	assert _runs(reply) == [_hex(TODAY_JOB)]
	assert _span_ids(reply)[1:] == ["4444444444444444", "6666666666666666"]
	assert reply["truncated"] is False
