# License: MIT

import json
from datetime import date, datetime
from typing import ClassVar
from unittest import mock

import duckdb
import pytest

from hub_erp.job_events import monitor_log, ship
from hub_erp.job_events.bucket import DayFiles

TODAY = date(2026, 12, 3)
SITE = "erp.acme.test"
BUCKET = "acme-erp"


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


def _request(uuid, timestamp, site=SITE):
	"""A request line as the same monitor writes it: it holds the visitor's IP address."""
	line = {
		"duration": 8000,
		"request": {
			"counter": 1,
			"ip": "203.0.113.7",
			"method": "GET",
			"path": "/api/method/ping",
			"response_length": 18,
			"status_code": 200,
		},
		"site": site,
		"timestamp": timestamp,
		"transaction_type": "request",
		"uuid": uuid,
	}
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
OTHER_SITE = _job("55555555-5555-4555-8555-555555555555", "2026-12-01 10:00:00+00:00", site="shop.acme.test")
REQUEST = _request("66666666-6666-4666-8666-666666666666", "2026-12-02 10:00:00+00:00")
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
	path = tmp_path / "monitor.json.log"
	with mock.patch.object(monitor_log, "log_file", return_value=str(path)):
		yield path


@pytest.fixture
def frappe():
	with mock.patch.object(ship, "frappe") as frappe:
		yield frappe


def _write(path, *lines):
	path.write_text("".join(line + "\n" for line in lines))


def _left(path):
	return path.read_text().splitlines()


def _rows(
	data: bytes, tmp_path, sql="SELECT name, job, site, status_code, error_type FROM day ORDER BY start_time"
):
	file = tmp_path / "day.parquet"
	file.write_bytes(data)
	return duckdb.sql(sql.replace("FROM day", f"FROM '{file}'")).fetchall()


def test_each_closed_day_goes_to_the_bucket_as_one_parquet_file_and_leaves_the_log(log, frappe, tmp_path):
	_write(log, DEC_1, DEC_2_FAILED, REQUEST, DEC_2_ITEMS, TODAY_JOB, TODAY_REQUEST)
	s3 = FakeS3()

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	assert sorted(s3.objects) == [
		f"job-events/v1/{SITE}/2026/2026-12-01.parquet",
		f"job-events/v1/{SITE}/2026/2026-12-02.parquet",
	]
	assert _rows(s3.objects[f"job-events/v1/{SITE}/2026/2026-12-02.parquet"], tmp_path) == [
		(
			"hub_erp.service.coverage.restamp_all",
			"hub_erp.service.coverage.restamp_all",
			SITE,
			2,
			"ValidationError",
		),
		("hub_erp.service.coverage.restamp_all", "hub_erp.service.coverage.restamp_all", SITE, 0, None),
		# The item is a child span: it carries the job and the site of its run.
		("hub_core.demo.item", "hub_erp.service.coverage.restamp_all", SITE, 1, None),
	]
	# Today is not closed, and every request line goes.
	assert _left(log) == [TODAY_JOB]
	frappe.log_error.assert_not_called()


def test_a_file_has_the_open_telemetry_columns_and_is_zstd(log, frappe, tmp_path):
	_write(log, DEC_1)
	s3 = FakeS3()

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	data = s3.objects[f"job-events/v1/{SITE}/2026/2026-12-01.parquet"]
	(row,) = _rows(
		data,
		tmp_path,
		"SELECT trace_id, parent_span_id, kind, start_time, end_time, attributes['hub_core.job.wait_us'] FROM day",
	)
	# The trace id is the line's uuid; 2026-12-01 23:59:58.5 UTC plus the 1.5 s the job took.
	assert row[:3] == ("11111111111141118111111111111111", None, 1)
	assert row[3:5] == (datetime(2026, 12, 1, 23, 59, 58, 500000), datetime(2026, 12, 2))
	assert row[5] == "4200"
	codecs = duckdb.sql(
		f"SELECT DISTINCT compression FROM parquet_metadata('{tmp_path / 'day.parquet'}')"
	).fetchall()
	assert codecs == [("ZSTD",)]


def test_shipping_a_day_again_merges_it_with_the_file_in_the_bucket(log, frappe, tmp_path):
	s3 = FakeS3()
	_write(log, DEC_2_FAILED)
	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	# The scheduler writes a line the job already wrote a second time, and a late line of the same day arrives.
	_write(log, DEC_2_FAILED, DEC_2_ITEMS)
	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	rows = _rows(
		s3.objects[f"job-events/v1/{SITE}/2026/2026-12-02.parquet"], tmp_path, "SELECT span_id FROM day"
	)
	assert len(rows) == 3 == len(set(rows))
	assert _left(log) == []


def test_the_other_sites_lines_stay_for_their_own_job(log, frappe):
	_write(log, OTHER_SITE, DEC_1)
	s3 = FakeS3()

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	assert list(s3.objects) == [f"job-events/v1/{SITE}/2026/2026-12-01.parquet"]
	assert _left(log) == [OTHER_SITE]


def test_with_no_bucket_nothing_is_uploaded_and_two_days_of_job_lines_stay(log, frappe):
	nov_30 = _job("88888888-8888-4888-8888-888888888888", "2026-11-30 12:00:00+00:00")
	_write(log, nov_30, DEC_1, DEC_2_FAILED, REQUEST, TODAY_JOB, TODAY_REQUEST)

	ship.ship_site(SITE, TODAY, None)

	assert _left(log) == [DEC_2_FAILED, TODAY_JOB]
	frappe.log_error.assert_not_called()


def test_a_failed_upload_keeps_the_day_seven_days_then_drops_it_with_an_error_log(log, frappe):
	nov_26 = _job("99999999-9999-4999-8999-999999999999", "2026-11-26 12:00:00+00:00")
	nov_27 = _job("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "2026-11-27 00:00:00+00:00")
	nov_26_too = _job("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "2026-11-26 23:00:00+00:00")
	_write(log, nov_26, nov_27, nov_26_too, DEC_1, REQUEST)
	s3 = FakeS3()
	s3.fail = True

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	assert s3.objects == {}
	# Seven days with today: 2026-11-27 to 2026-12-03.
	assert _left(log) == [nov_27, DEC_1]
	failed, dropped = (call.kwargs for call in frappe.log_error.call_args_list)
	assert failed["title"] == "Job events: upload failed"
	assert "of erp.acme.test from 2026-11-27, 2026-12-01 could not be uploaded" in failed["message"]
	assert "the bucket is down" not in failed["message"]
	assert dropped["title"] == "Job events: unshipped job runs dropped"
	assert "2 job runs" in dropped["message"]


def test_a_failed_night_writes_one_error_log_before_anything_is_dropped(log, frappe):
	_write(log, DEC_1, DEC_2_FAILED)
	s3 = FakeS3()
	s3.fail = True

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	assert _left(log) == [DEC_1, DEC_2_FAILED]
	frappe.log_error.assert_called_once()
	assert "2026-12-01, 2026-12-02 could not be uploaded" in frappe.log_error.call_args.kwargs["message"]


def test_a_day_the_bucket_holds_a_different_size_of_is_not_taken_out_of_the_log(log, frappe):
	_write(log, DEC_1)
	s3 = FakeS3()
	s3.head_object = lambda Bucket, Key: {"ContentLength": 1}

	ship.ship_site(SITE, TODAY, DayFiles(s3, BUCKET, SITE))

	assert _left(log) == [DEC_1]


def test_a_bucket_that_cannot_be_reached_keeps_seven_days(log, frappe):
	_write(log, DEC_1, REQUEST)

	with (
		mock.patch.object(ship, "site_day_files", side_effect=ConnectionError("no credentials")),
		mock.patch.object(ship, "_today", return_value=TODAY),
	):
		frappe.local.site = SITE
		ship.ship()

	assert _left(log) == [DEC_1]
	frappe.log_error.assert_called_once()
	assert frappe.log_error.call_args.kwargs["title"] == "Job events: bucket could not be reached"
	assert "no credentials" not in frappe.log_error.call_args.kwargs["message"]


def test_a_line_that_is_not_a_monitor_line_goes(log, frappe):
	_write(log, "not json", '{"transaction_type": "job"}', TODAY_JOB)

	ship.ship_site(SITE, TODAY, None)

	assert _left(log) == [TODAY_JOB]
