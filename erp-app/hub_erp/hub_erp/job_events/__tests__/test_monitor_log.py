# License: MIT

from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest

from hub_erp.job_events import monitor_log

NIGHT = datetime(2026, 12, 3, 0, 5, tzinfo=UTC)


@pytest.fixture
def log(tmp_path):
	path = tmp_path / "monitor.json.log"
	with (
		mock.patch.object(monitor_log, "log_file", return_value=str(path)),
		mock.patch.object(monitor_log, "frappe") as frappe,
	):
		yield path, frappe


def test_a_rotation_moves_the_live_file_into_the_closed_files_by_its_time(log):
	path, _ = log
	path.write_text('{"transaction_type":"job"}\n')

	closed = monitor_log.rotate(NIGHT)

	assert not path.exists()
	assert closed.path == str(path.parent / "job-events" / "monitor.json.log.2026-12-03T000500.000000Z")
	assert monitor_log.closed_files() == [closed]
	assert [raw for raw, _ in closed.lines()] == ['{"transaction_type":"job"}\n']


def test_an_empty_or_missing_live_file_is_not_rotated(log):
	path, _ = log

	assert monitor_log.rotate(NIGHT) is None
	path.write_text("")
	assert monitor_log.rotate(NIGHT) is None
	assert monitor_log.closed_files() == []


def test_the_closed_files_come_oldest_first(log):
	path, _ = log
	for hours in (1, 3, 2):
		path.write_text("line\n")
		monitor_log.rotate(NIGHT + timedelta(hours=hours))

	assert [closed.rotated_at.hour for closed in monitor_log.closed_files()] == [1, 2, 3]


def test_the_hourly_check_rotates_a_live_file_past_its_cap(log):
	path, frappe = log
	path.write_text("x" * 60 + "\n")

	with mock.patch.object(monitor_log, "MAX_BYTES", 50):
		monitor_log.check_size()

	assert not path.exists()
	assert len(monitor_log.closed_files()) == 1
	frappe.log_error.assert_not_called()


def test_a_live_file_under_its_cap_stays(log):
	path, _ = log
	path.write_text("x\n")

	with mock.patch.object(monitor_log, "MAX_BYTES", 50):
		monitor_log.check_size()

	assert path.read_text() == "x\n"


def test_closed_files_past_their_cap_lose_the_oldest_first_with_one_error_log(log):
	path, frappe = log
	for hours in range(4):
		path.write_text("x" * 99 + "\n")
		monitor_log.rotate(NIGHT + timedelta(hours=hours))

	# Four files of 100 bytes; a cap of 250 keeps the newest two.
	with mock.patch.object(monitor_log, "CLOSED_MAX_BYTES", 250):
		monitor_log.check_size()

	assert [closed.rotated_at.hour for closed in monitor_log.closed_files()] == [2, 3]
	frappe.log_error.assert_called_once()
