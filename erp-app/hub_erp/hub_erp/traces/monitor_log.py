# License: MIT
"""The framework's monitor log, `logs/monitor.json.log`, and its closed files (docs/erp-app/traces-shipping.md).

The framework appends to the live file under its `monitor_flush` file lock, and never deletes from it. Hub Core never
edits it. It rotates it, the way logrotate does: under the same lock it renames the live file into
`logs/traces/`, and the framework's next flush starts a new live file. The nightly job (ship.py) rotates, ships
the closed files, and deletes a closed file once it is done with it. A closed file holds the lines of every site of
the bench, so each site records in a small side file (`<closed file>.sites.json`) that it is done with it.

`check_size`, an hourly job, rotates the live file early when it grows past `MAX_BYTES`, and deletes the oldest closed
files when all of them together grow past `CLOSED_MAX_BYTES`.
"""

import json
import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime

import frappe
from frappe.monitor import log_file
from frappe.utils.synchronization import filelock
from pydantic import ValidationError

from hub_erp.traces.types.monitor_line import MonitorLine

# The framework's own lock around a write to the live file (frappe/monitor.py, `flush`).
LOCK = "monitor_flush"
LOCK_TIMEOUT = 30
# Hub Core's lock around the side files and the deletes of closed files, for the nightly jobs of a bench's sites.
CLOSED_LOCK = "hub_core_traces"
FOLDER = "traces"
CLOSED_PREFIX = "monitor.json.log."
SITES_SUFFIX = ".sites.json"
# The rotation time in a closed file's name, in UTC.
STAMP = "%Y-%m-%dT%H%M%S.%fZ"
# The live file is rotated early past this size, and the closed files together hold at most `CLOSED_MAX_BYTES`.
MAX_BYTES = 200 * 1024 * 1024
CLOSED_MAX_BYTES = 1024 * 1024 * 1024

# What a site records about a closed file.
SHIPPED = "shipped"
NO_BUCKET = "no bucket"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClosedFile:
	path: str
	rotated_at: datetime

	def raw_lines(self) -> Iterator[str]:
		"""Each line of the file, as written."""
		with open(self.path, encoding="utf-8", errors="replace") as f:
			yield from f

	def lines(self) -> Iterator[tuple[str, MonitorLine | None]]:
		"""Each line of the file, as written and parsed."""
		for raw in self.raw_lines():
			yield raw, parse(raw)

	def sites(self) -> dict[str, str]:
		"""What each site recorded about the file: `SHIPPED` or `NO_BUCKET`."""
		try:
			with open(self.path + SITES_SUFFIX, encoding="utf-8") as f:
				return json.load(f)
		except FileNotFoundError, ValueError:
			return {}

	def record(self, site: str, state: str) -> None:
		with filelock(CLOSED_LOCK, is_global=True, timeout=LOCK_TIMEOUT):
			if not os.path.exists(self.path):
				return
			sites = {**self.sites(), site: state}
			with open(self.path + SITES_SUFFIX, "w", encoding="utf-8") as f:
				json.dump(sites, f)

	def size(self) -> int:
		try:
			return os.path.getsize(self.path)
		except FileNotFoundError:
			return 0

	def delete(self) -> None:
		for path in (self.path, self.path + SITES_SUFFIX):
			try:
				os.remove(path)
			except FileNotFoundError:
				pass


def parse(raw: str) -> MonitorLine | None:
	"""The monitor line in `raw`, or None when it is not one."""
	try:
		return MonitorLine.model_validate_json(raw)
	except ValueError, ValidationError:
		return None


def live_lines() -> Iterator[str]:
	"""Each line of the live file, as written. None when the file is not there yet."""
	try:
		with open(log_file(), encoding="utf-8", errors="replace") as f:
			yield from f
	except FileNotFoundError:
		return


def rotate(now: datetime | None = None) -> ClosedFile | None:
	"""Moves the live file into the closed files, under the framework's lock. None when it is missing or empty."""
	now = now or datetime.now(UTC)
	path = log_file()

	with filelock(LOCK, is_global=True, timeout=LOCK_TIMEOUT):
		try:
			if os.path.getsize(path) == 0:
				return None
		except FileNotFoundError:
			return None

		os.makedirs(_folder(), exist_ok=True)
		closed = ClosedFile(os.path.join(_folder(), f"{CLOSED_PREFIX}{now:{STAMP}}"), now)
		os.rename(path, closed.path)

	return closed


def closed_files() -> list[ClosedFile]:
	"""The closed files, oldest first."""
	try:
		names = os.listdir(_folder())
	except FileNotFoundError:
		return []

	files = []
	for name in names:
		if not name.startswith(CLOSED_PREFIX) or name.endswith(SITES_SUFFIX):
			continue
		try:
			rotated_at = datetime.strptime(name.removeprefix(CLOSED_PREFIX), STAMP).replace(tzinfo=UTC)
		except ValueError:
			continue
		files.append(ClosedFile(os.path.join(_folder(), name), rotated_at))

	return sorted(files, key=lambda closed: closed.rotated_at)


def delete(closed: ClosedFile) -> None:
	with filelock(CLOSED_LOCK, is_global=True, timeout=LOCK_TIMEOUT):
		closed.delete()


def check_size() -> None:
	"""The hourly job (hooks.py): rotates the live file when it is past `MAX_BYTES`, and deletes the oldest closed
	files while all of them together are past `CLOSED_MAX_BYTES`, with one Error Log. Never raises."""
	try:
		if os.path.getsize(log_file()) > MAX_BYTES:
			rotate()
	except FileNotFoundError:
		pass
	except Exception:
		logger.exception("The monitor log could not be rotated")

	try:
		_cap_closed()
	except Exception:
		logger.exception("The closed monitor logs could not be cut to their size cap")


def _cap_closed() -> None:
	files = closed_files()
	total = sum(closed.size() for closed in files)
	dropped = []

	while files and total > CLOSED_MAX_BYTES:
		oldest = files.pop(0)
		total -= oldest.size()
		delete(oldest)
		dropped.append(oldest.rotated_at)

	if dropped:
		frappe.log_error(
			title="Traces: closed monitor logs were full",
			message=f"The closed monitor logs grew past {CLOSED_MAX_BYTES // (1024 * 1024)} MB, so the "
			f"{len(dropped)} oldest (closed from {dropped[0]:%Y-%m-%d %H:%M} UTC) were deleted. Their job runs that "
			"were not shipped yet are not in the bucket.",
		)


def _folder() -> str:
	return os.path.join(os.path.dirname(log_file()), FOLDER)
