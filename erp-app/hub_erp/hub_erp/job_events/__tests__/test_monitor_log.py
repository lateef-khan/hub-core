# License: MIT

from unittest import mock

import pytest

from hub_erp.job_events import monitor_log


@pytest.fixture
def log(tmp_path):
	path = tmp_path / "monitor.json.log"
	with (
		mock.patch.object(monitor_log, "log_file", return_value=str(path)),
		mock.patch.object(monitor_log, "frappe") as frappe,
	):
		yield path, frappe


def test_a_file_past_its_cap_loses_its_oldest_lines_and_logs_once(log):
	path, frappe = log
	# Ten lines of 10 bytes; a cap of 50 bytes cut down to 30 keeps the newest three.
	path.write_text("".join(f"-line {n:03}\n" for n in range(10)))

	with mock.patch.object(monitor_log, "MAX_BYTES", 50), mock.patch.object(monitor_log, "CAP_TO", 30):
		monitor_log.cap()

	assert path.read_text().splitlines() == ["-line 007", "-line 008", "-line 009"]
	frappe.log_error.assert_called_once()


def test_a_file_under_its_cap_is_not_touched(log):
	path, frappe = log
	path.write_text("-line 000\n")

	with mock.patch.object(monitor_log, "MAX_BYTES", 50):
		monitor_log.cap()

	assert path.read_text() == "-line 000\n"
	frappe.log_error.assert_not_called()


def test_no_file_is_no_error(log):
	path, frappe = log

	monitor_log.cap()

	assert not path.exists()
	frappe.log_error.assert_not_called()
