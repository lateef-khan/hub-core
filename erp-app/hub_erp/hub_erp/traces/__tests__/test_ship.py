import json
from datetime import UTC, datetime, timedelta
from typing import ClassVar
from unittest import mock

import duckdb
import pytest
import time_machine

from hub_erp.traces import monitor_log, outside_log, ship
from hub_erp.traces.bucket import DayFiles

NIGHT = datetime(2026, 12, 3, 0, 5, tzinfo=UTC)
SITE = "erp.acme.test"
BUCKET = "acme-erp"
OTHER = "shop.acme.test"
BENCH = {SITE, OTHER}


def _job(uuid, timestamp, site=SITE, method="hub_erp.service.coverage.restamp_all", **changes):
	"""A job line as the framework's monitor (v16.54.0) writes it (frappe/monitor.py: `Monitor.store`)."""
	line = {
		"duration": 1500000,
		"job": {"method": method, "scheduled": True, "wait": 4200},
		"job_id": f"job-{uuid[:8]}",
		"site": site,
		"timestamp": timestamp,
		"transaction_type": "job",
		"uuid": uuid,
	}
	line.update(changes)
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


def _request(uuid, timestamp, site=SITE, auth=None, path="/api/method/ping"):
	"""A request line as the same monitor writes it: it holds the visitor's IP address. `auth` is how the caller signed
	in, as Hub Core's `before_request` hook adds it; a Desk click has `session`."""
	line = {
		"duration": 8000,
		"request": {
			"counter": 1,
			"ip": "203.0.113.7",
			"method": "GET",
			"path": path,
			"response_length": 18,
			"status_code": 200,
		},
		"site": site,
		"timestamp": timestamp,
		"transaction_type": "request",
		"uuid": uuid,
	}
	if auth:
		line["hub_core_auth"] = auth
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


DEC_1 = _job("11111111-1111-4111-8111-111111111111", "2026-12-01 23:59:58.500000+00:00")
DEC_2_FAILED = _job(
	"22222222-2222-4222-8222-222222222222", "2026-12-02 08:00:00+00:00", exception="ValidationError"
)
DEC_2_ITEMS = _job(
	"33333333-3333-4333-8333-333333333333",
	"2026-12-02 09:00:00+00:00",
	hub_core_items=[
		{
			"name": "hub_core.demo.item",
			"start": 1796202000100000000,
			"end": 1796202000200000000,
			"status": "OK",
		}
	],
)
TODAY_JOB = _job("44444444-4444-4444-8444-444444444444", "2026-12-03 00:01:00+00:00")
OTHER_SITE = _job("55555555-5555-4555-8555-555555555555", "2026-12-01 10:00:00+00:00", site=OTHER)
REQUEST = _request("66666666-6666-4666-8666-666666666666", "2026-12-02 10:00:00+00:00", auth="session")
API_CALL = _request("88888888-8888-4888-8888-888888888888", "2026-12-02 11:00:00+00:00", auth="token")
TODAY_REQUEST = _request("77777777-7777-4777-8777-777777777777", "2026-12-03 00:02:00+00:00")


class NotThere(Exception):
	"""What botocore raises for a key the bucket does not have."""

	response: ClassVar[dict] = {"Error": {"Code": "NoSuchKey"}}


class FakeS3:
	"""The few boto3 S3 calls the day files make, on a dict."""

	def __init__(self):
		self.objects: dict[str, bytes] = {}
		self.fail = False

	def put_object(self, Bucket, Key, Body, ContentType):
		if self.fail:
			raise ConnectionError("the bucket is down")
		self.objects[Key] = Body

	def head_object(self, Bucket, Key):
		return {"ContentLength": len(self.objects[Key])}

	def get_object(self, Bucket, Key):
		if self.fail:
			raise ConnectionError("the bucket is down")
		if Key not in self.objects:
			raise NotThere()
		return {"Body": mock.Mock(read=mock.Mock(return_value=self.objects[Key]))}


@pytest.fixture
def log(tmp_path):
	"""The live monitor log; the closed ones go to `traces/` next to it."""
	path = tmp_path / "monitor.json.log"
	with (
		mock.patch.object(monitor_log, "log_file", return_value=str(path)),
		mock.patch.object(monitor_log, "frappe"),
	):
		yield path


@pytest.fixture
def frappe():
	with mock.patch.object(ship, "frappe") as frappe:
		yield frappe


def _close(path, *lines, at=NIGHT):
	"""Writes `lines` to the live file, as the framework's flush does, and rotates it at `at`."""
	path.write_text("".join(line + "\n" for line in lines))
	return monitor_log.rotate(at)


def _closed(path):
	folder = path.parent / "traces"
	return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def _rows(
	data: bytes,
	tmp_path,
	sql="SELECT name, attributes['code.function.name'], attributes['hub_core.site'], status_code, error_type, events "
	"FROM day ORDER BY start_time",
):
	file = tmp_path / "day.parquet"
	file.write_bytes(data)
	return duckdb.sql(sql.replace("FROM day", f"FROM '{file}'")).fetchall()


def _key(day):
	return f"traces/v3/{SITE}/2026/{day}.parquet"


def test_the_live_file_is_rotated_shipped_per_day_and_the_closed_file_deleted(log, frappe, tmp_path):
	log.write_text(
		"".join(line + "\n" for line in (DEC_1, DEC_2_FAILED, REQUEST, DEC_2_ITEMS, TODAY_JOB, TODAY_REQUEST))
	)
	s3 = FakeS3()

	with (
		mock.patch.object(ship, "site_day_files", return_value=DayFiles(s3, BUCKET, SITE)),
		mock.patch.object(ship, "get_sites", return_value=[SITE]),
	):
		frappe.local.site = SITE
		ship.ship()

	assert sorted(s3.objects) == [_key("2026-12-01"), _key("2026-12-02"), _key("2026-12-03")]
	assert _rows(s3.objects[_key("2026-12-02")], tmp_path) == [
		(
			"hub_erp.service.coverage.restamp_all",
			"hub_erp.service.coverage.restamp_all",
			SITE,
			2,
			"ValidationError",
			[],
		),
		("hub_erp.service.coverage.restamp_all", "hub_erp.service.coverage.restamp_all", SITE, 0, None, []),
		("hub_core.demo.item", None, None, 1, None, []),
	]
	assert not log.exists()
	assert _closed(log) == []
	frappe.log_error.assert_not_called()


def test_an_api_call_is_shipped_in_the_same_day_file_with_no_ip_and_a_desk_click_is_not(
	log, frappe, tmp_path
):
	_close(log, REQUEST, DEC_2_FAILED, API_CALL)
	s3 = FakeS3()

	ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	(data,) = s3.objects.values()
	assert _rows(
		data,
		tmp_path,
		"SELECT name, kind, attributes['code.function.name'], attributes['hub_core.request.auth'] FROM day",
	) == [
		("hub_erp.service.coverage.restamp_all", 5, "hub_erp.service.coverage.restamp_all", None),
		("GET /api/method/ping", 2, "ping", "token"),
	]
	assert b"203.0.113.7" not in data


def test_a_file_has_the_open_telemetry_columns_and_is_zstd(log, frappe, tmp_path):
	_close(log, DEC_1)
	s3 = FakeS3()

	ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	(row,) = _rows(
		s3.objects[_key("2026-12-01")],
		tmp_path,
		"SELECT trace_id, parent_span_id, kind, start_time, end_time, attributes['hub_core.job.wait_us'] FROM day",
	)
	assert row[:3] == ("11111111111141118111111111111111", None, 5)
	assert row[3:5] == (datetime(2026, 12, 1, 23, 59, 58, 500000), datetime(2026, 12, 2))
	assert row[5] == "4200"
	codecs = duckdb.sql(
		f"SELECT DISTINCT compression FROM parquet_metadata('{tmp_path / 'day.parquet'}')"
	).fetchall()
	assert codecs == [("ZSTD",)]


def test_a_day_in_two_closed_files_is_merged_into_one_file_with_each_span_once(log, frappe, tmp_path):
	s3 = FakeS3()
	_close(log, DEC_2_FAILED, at=NIGHT - timedelta(hours=12))
	ship.ship_site(SITE, NIGHT - timedelta(hours=12), DayFiles(s3, BUCKET, SITE), {SITE})

	_close(log, DEC_2_FAILED, DEC_2_ITEMS)
	ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	rows = _rows(s3.objects[_key("2026-12-02")], tmp_path, "SELECT span_id FROM day")
	assert len(rows) == 3 == len(set(rows))
	assert _closed(log) == []


def test_a_closed_file_waits_for_every_site_with_job_lines_in_it(log, frappe):
	_close(log, OTHER_SITE, DEC_1)

	ship.ship_site(SITE, NIGHT, DayFiles(FakeS3(), BUCKET, SITE), BENCH)
	assert len(_closed(log)) == 2

	ship.ship_site(OTHER, NIGHT, DayFiles(FakeS3(), BUCKET, OTHER), BENCH)
	assert _closed(log) == []


def test_a_closed_file_waits_for_a_site_whose_own_list_keeps_a_desk_call_in_it(log, frappe, tmp_path):
	listed_on_other = _request(
		"99999999-9999-4999-8999-999999999999",
		"2026-12-02 12:00:00+00:00",
		site=OTHER,
		auth="session",
		path="/api/method/acme.api.orders",
	)
	_close(log, DEC_1, listed_on_other)

	with mock.patch.object(ship.calls, "recorded_methods", return_value=()):
		ship.ship_site(SITE, NIGHT, DayFiles(FakeS3(), BUCKET, SITE), BENCH)
	assert len(_closed(log)) == 2

	other = FakeS3()
	with mock.patch.object(ship.calls, "recorded_methods", return_value=("acme.api.",)):
		ship.ship_site(OTHER, NIGHT, DayFiles(other, BUCKET, OTHER), BENCH)

	(data,) = other.objects.values()
	assert _rows(data, tmp_path, "SELECT name, attributes['hub_core.site'] FROM day") == [
		("GET /api/method/acme.api.orders", OTHER)
	]
	assert _closed(log) == []


def test_a_site_no_longer_on_the_bench_does_not_hold_a_file(log, frappe):
	_close(log, OTHER_SITE, DEC_1)

	ship.ship_site(SITE, NIGHT, DayFiles(FakeS3(), BUCKET, SITE), {SITE})

	assert _closed(log) == []


def test_with_no_bucket_nothing_is_uploaded_and_a_closed_file_stays_two_days(log, frappe):
	_close(log, DEC_1, REQUEST)

	ship.ship_site(SITE, NIGHT, None, {SITE})
	assert len(_closed(log)) == 2

	ship.ship_site(SITE, NIGHT + timedelta(days=2, minutes=1), None, {SITE})
	assert _closed(log) == []
	frappe.log_error.assert_not_called()


def test_a_failed_upload_writes_one_error_log_a_night_and_the_file_goes_after_seven_days(log, frappe):
	_close(log, DEC_1, DEC_2_FAILED, REQUEST)
	s3 = FakeS3()
	s3.fail = True

	ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	assert s3.objects == {}
	assert len(_closed(log)) == 1
	frappe.log_error.assert_called_once()
	assert "2026-12-01, 2026-12-02" in frappe.log_error.call_args.kwargs["message"]

	frappe.log_error.reset_mock()
	ship.ship_site(SITE, NIGHT + timedelta(days=7, minutes=1), DayFiles(s3, BUCKET, SITE), {SITE})

	assert _closed(log) == []
	frappe.log_error.assert_called_once()
	assert frappe.log_error.call_args.kwargs["title"] == "Traces: unshipped runs and calls dropped"


def test_the_dropped_error_log_names_only_the_sites_that_did_not_ship(log, frappe):
	_close(log, OTHER_SITE, DEC_1)
	ship.ship_site(SITE, NIGHT, DayFiles(FakeS3(), BUCKET, SITE), BENCH)
	failing = FakeS3()
	failing.fail = True
	ship.ship_site(OTHER, NIGHT, DayFiles(failing, BUCKET, OTHER), BENCH)

	frappe.log_error.reset_mock()
	ship.ship_site(OTHER, NIGHT + timedelta(days=7, minutes=1), DayFiles(failing, BUCKET, OTHER), BENCH)

	assert _closed(log) == []
	frappe.log_error.assert_called_once()
	assert frappe.log_error.call_args.kwargs["message"].startswith(
		f"Job runs and API calls of {OTHER} could not"
	)


def test_a_closed_file_another_site_deleted_is_skipped_and_the_next_one_shipped(log, frappe):
	gone = _close(log, DEC_1, at=NIGHT - timedelta(hours=1))
	_close(log, DEC_2_FAILED)
	gone.delete()
	s3 = FakeS3()

	with mock.patch.object(
		monitor_log, "closed_files", side_effect=[[gone, *monitor_log.closed_files()], []]
	):
		ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	assert sorted(s3.objects) == [_key("2026-12-02")]
	frappe.log_error.assert_not_called()


def test_recording_a_deleted_closed_file_writes_no_side_file(log):
	closed = _close(log, DEC_1)
	closed.delete()

	closed.record(SITE, monitor_log.SHIPPED)

	assert _closed(log) == []


def test_a_day_the_bucket_holds_a_different_size_of_keeps_its_closed_file(log, frappe):
	_close(log, DEC_1)
	s3 = FakeS3()
	s3.head_object = lambda Bucket, Key: {"ContentLength": 1}

	ship.ship_site(SITE, NIGHT, DayFiles(s3, BUCKET, SITE), {SITE})

	assert len(_closed(log)) == 1


def test_a_bucket_that_cannot_be_reached_keeps_the_closed_file_and_writes_one_error_log(log, frappe):
	log.write_text(DEC_1 + "\n")

	with (
		mock.patch.object(ship, "site_day_files", side_effect=ConnectionError("no credentials")),
		mock.patch.object(ship, "get_sites", return_value=[SITE]),
	):
		frappe.local.site = SITE
		ship.ship()

	assert len(_closed(log)) == 1
	frappe.log_error.assert_called_once()
	assert frappe.log_error.call_args.kwargs["title"] == "Traces: bucket could not be reached"


def test_a_file_closed_while_the_site_ships_waits_for_the_next_night(log, frappe):
	"""Another site's nightly job (or the hourly check) rotates the shared log while this site uploads."""
	_close(log, DEC_1)
	s3 = FakeS3()
	upload = s3.put_object

	def put_object(**call):
		upload(**call)
		log.write_text(DEC_2_FAILED + "\n")
		monitor_log.rotate(NIGHT + timedelta(minutes=1))

	s3.put_object = put_object

	ship.ship_site(SITE, NIGHT + timedelta(minutes=2), DayFiles(s3, BUCKET, SITE), {SITE})

	assert _closed(log) == ["monitor.json.log.2026-12-03T000600.000000Z"]


def _outside(trace, span, parent, start, name="process order"):
	"""One cleaned request as the receive method writes it (outside.py): a span of the stack's order worker."""
	return {
		"resourceSpans": [
			{
				"resource": {
					"attributes": [{"key": "service.name", "value": {"stringValue": "order-worker"}}]
				},
				"scopeSpans": [
					{
						"scope": {"name": "orders", "version": "1.0.0"},
						"spans": [
							{
								"traceId": trace,
								"spanId": span,
								**({"parentSpanId": parent} if parent else {}),
								"name": name,
								"kind": 5,
								"startTimeUnixNano": str(start),
								"endTimeUnixNano": str(start + 1_000_000),
								"attributes": [],
								"status": {"code": 2},
								"events": [
									{
										"timeUnixNano": str(start),
										"name": "exception",
										"attributes": [
											{"key": "exception.type", "value": {"stringValue": "OrderError"}}
										],
									}
								],
							}
						],
					}
				],
			}
		]
	}


DEC_2_NS = 1796205600000000000
DEC_1_LAST_NS = 1796169599999000000
REMOTE = _outside("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "4444444444444444", "5555555555555555", DEC_2_NS)
LATE = _outside(
	"cccccccccccccccccccccccccccccccc", "6666666666666666", None, DEC_1_LAST_NS, name="nightly sync"
)


@pytest.fixture
def outside(tmp_path, log):
	"""The site's outside span log, next to the monitor log."""
	with mock.patch.object(outside_log, "log_file", return_value=str(log)):
		yield tmp_path / "otlp"


def _sent(*requests):
	for request in requests:
		outside_log.append(SITE, json.dumps(request, separators=(",", ":")))


def test_outside_spans_go_into_the_day_file_of_their_own_start_day_once_and_their_closed_file_is_deleted(
	outside, log, frappe, tmp_path
):
	_close(log, DEC_2_FAILED)
	_sent(REMOTE, LATE, REMOTE)
	s3 = FakeS3()

	with (
		time_machine.travel(NIGHT + timedelta(minutes=1), tick=False),
		mock.patch.object(ship, "site_day_files", return_value=DayFiles(s3, BUCKET, SITE)),
		mock.patch.object(ship, "get_sites", return_value=[SITE]),
	):
		frappe.local.site = SITE
		ship.ship()

	assert sorted(s3.objects) == [_key("2026-12-01"), _key("2026-12-02")]
	assert _rows(
		s3.objects[_key("2026-12-02")],
		tmp_path,
		"SELECT trace_id, parent_span_id, name, kind, service_name, scope_name, error_type FROM day ORDER BY start_time",
	) == [
		(
			"22222222222242228222222222222222",
			None,
			"hub_erp.service.coverage.restamp_all",
			5,
			"hub-erp",
			"hub_erp.traces",
			"ValidationError",
		),
		(
			"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
			"5555555555555555",
			"process order",
			5,
			"order-worker",
			"orders",
			"OrderError",
		),
	]
	assert _rows(s3.objects[_key("2026-12-01")], tmp_path, "SELECT name FROM day") == [("nightly sync",)]
	assert list(outside.iterdir()) == []
	frappe.log_error.assert_not_called()


def test_outside_spans_wait_while_the_upload_fails_and_go_with_an_error_log_after_7_days(outside, frappe):
	_sent(REMOTE)
	s3 = FakeS3()
	s3.fail = True

	ship.ship_outside(SITE, NIGHT, DayFiles(s3, BUCKET, SITE))

	assert len(outside_log.closed_files(SITE)) == 1
	assert "2026-12-02" in frappe.log_error.call_args.kwargs["message"]

	ship.ship_outside(SITE, NIGHT + timedelta(days=8), DayFiles(s3, BUCKET, SITE))

	assert outside_log.closed_files(SITE) == []
	assert frappe.log_error.call_args.kwargs["title"] == "Traces: unshipped outside spans dropped"


def test_with_no_bucket_outside_spans_are_kept_2_days_for_the_page_then_deleted_with_no_error_log(
	outside, frappe
):
	_sent(REMOTE)

	ship.ship_outside(SITE, NIGHT, None)
	ship.ship_outside(SITE, NIGHT + timedelta(days=1, hours=23), None)
	assert len(outside_log.closed_files(SITE)) == 1

	ship.ship_outside(SITE, NIGHT + timedelta(days=2, hours=1), None)
	assert outside_log.closed_files(SITE) == []
	frappe.log_error.assert_not_called()
