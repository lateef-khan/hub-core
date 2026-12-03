# License: MIT
"""The framework's monitor log, `logs/monitor.json.log`: one file for every site of the bench
(docs/erp-app/job-events.md).

The framework only ever appends to it, under its `monitor_flush` file lock, and never deletes from it. Hub Core
rewrites it under the same lock: the nightly job (ship.py) takes out what it shipped, every request line (they hold
the visitor's IP address) and what is too old to keep, and `cap` drops the oldest lines when the file grows past
`MAX_BYTES`. A writer that waits on the lock too long fails and writes later: the framework keeps its lines in Redis
until its flush is done, and `items.flush_now` leaves them there for it.
"""

import logging
import os
from collections.abc import Callable, Iterator

import frappe
from frappe.monitor import log_file
from frappe.utils.synchronization import filelock
from pydantic import ValidationError

from hub_erp.job_events.types.monitor_line import MonitorLine

# The framework's own lock around a write to the file (frappe/monitor.py, `flush`).
LOCK = "monitor_flush"
LOCK_TIMEOUT = 30
# The file holds at most this much. Past it, `cap` drops the oldest lines down to `CAP_TO`.
MAX_BYTES = 200 * 1024 * 1024
CAP_TO = MAX_BYTES * 3 // 4

logger = logging.getLogger(__name__)


def parse(raw: str) -> MonitorLine | None:
	"""The monitor line in `raw`, or None when it is not one."""
	try:
		return MonitorLine.model_validate_json(raw)
	except ValueError, ValidationError:
		return None


def lines() -> Iterator[tuple[str, MonitorLine | None]]:
	"""Each line of the file, as written and parsed. Read with no lock: a writer only ever appends, and a line it is
	writing now is not one yet."""
	try:
		with open(log_file(), encoding="utf-8", errors="replace") as f:
			for raw in f:
				yield raw, parse(raw)
	except FileNotFoundError:
		return


def rewrite(keep: Callable[[MonitorLine | None], bool]) -> int:
	"""Keeps only the lines `keep` says yes to, under the framework's lock. Returns the number it dropped."""
	path = log_file()
	dropped = 0

	with filelock(LOCK, is_global=True, timeout=LOCK_TIMEOUT):
		if not os.path.exists(path):
			return 0

		with (
			open(path, encoding="utf-8", errors="replace") as source,
			open(_temp(path), "w", encoding="utf-8") as kept,
		):
			for raw in source:
				if keep(parse(raw)):
					kept.write(raw if raw.endswith("\n") else raw + "\n")
				else:
					dropped += 1

		os.replace(_temp(path), path)

	return dropped


def cap() -> None:
	"""Drops the oldest lines when the file is larger than `MAX_BYTES`, down to `CAP_TO`, and logs it once. The
	framework appends in time order, so the first lines are the oldest. Never raises."""
	try:
		path = log_file()
		if os.path.getsize(path) <= MAX_BYTES:
			return

		with filelock(LOCK, is_global=True, timeout=LOCK_TIMEOUT):
			too_much = os.path.getsize(path) - CAP_TO
			if too_much <= 0:
				return

			with open(path, "rb") as source, open(_temp(path), "wb") as kept:
				_skip(source, too_much)
				for raw in source:
					kept.write(raw)

			os.replace(_temp(path), path)

		frappe.log_error(
			title="Job events: the monitor log was full",
			message=f"{path} grew past {MAX_BYTES // (1024 * 1024)} MB, so its oldest lines were dropped. "
			"Their job runs are not in the bucket.",
			defer_insert=True,
		)
	except FileNotFoundError:
		return
	except Exception:
		logger.exception("The monitor log could not be cut to its size cap")


def _skip(source, size: int) -> None:
	"""Reads past `size` bytes of `source` and the rest of the line they end in."""
	skipped = 0
	for raw in source:
		skipped += len(raw)
		if skipped >= size:
			return


def _temp(path: str) -> str:
	return f"{path}.hub-core-rewrite"
