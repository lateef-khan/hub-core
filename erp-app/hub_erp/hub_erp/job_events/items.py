# License: MIT
"""A job's work items, recorded in the job's line of the framework's monitor (docs/erp-app/job-events.md).

The framework's monitor (`frappe.monitor`, on with `monitor: 1`) writes one line per background job run: its method,
start, duration, queue wait and, when it failed, the exception's class. `job_item` adds the job's items to that line
as it goes, through the monitor's own `add_data_to_monitor`, so the items done before a crash are in the line too.
`flush_now`, an `after_job` hook that runs after the framework's `monitor.stop`, appends the job's own line to
`logs/monitor.json.log` at once, so a Redis restart does not lose it. It does not touch the Redis list: the
scheduler's flush writes the line again later, and `convert` writes a repeated job line once. It then checks the
file's size cap (monitor_log.py).

Nothing here raises into the job. With the monitor off, or outside a background job, an item is not recorded.
"""

import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

import frappe
from frappe.monitor import add_data_to_monitor, get_trace_id, log_file
from frappe.utils.synchronization import filelock

from hub_erp.job_events import monitor_log, privacy
from hub_erp.job_events.names import ERROR_TYPE, ITEMS_KEY

# The items one job run records at most. The line waits in Redis, so it is kept small. Past the cap the items are
# not recorded; the first one is logged.
MAX_ITEMS = 1000
# Where the current job's items wait, on `frappe.local`: the monitor's trace id, the list in its line and whether the
# cap was hit.
RUNNING = "hub_erp_job_items"

logger = logging.getLogger(__name__)


class JobItem:
	"""The item a `job_item` block gets. Its attributes pass the allow-list (privacy.py)."""

	def __init__(self, name: str, attributes: dict, allowed: dict[str, frozenset[str]]):
		self._name = name
		self._attributes = attributes
		self._allowed = allowed

	def set_attributes(self, attributes: dict[str, object]) -> None:
		try:
			self._attributes.update(privacy.clean(self._name, attributes, self._allowed))
		except Exception:
			logger.exception("A job item attribute could not be set")

	def set_attribute(self, key: str, value: object) -> None:
		self.set_attributes({key: value})


@contextmanager
def job_item(name: str, attributes: dict[str, object] | None = None) -> Iterator[JobItem]:
	"""Records the block as one item named `name`, a name on the allow-list, in the current job's monitor line.

	The item ends OK, or ERROR with `error.type` when the block raises. The block's own errors pass through."""
	item, allowed = _start(name, attributes or {})
	handle = JobItem(name, item["attributes"] if item else {}, allowed)

	try:
		yield handle
	except BaseException as error:
		_end(item, error)
		raise
	else:
		_end(item, None)


def flush_now(*_args, **_rest) -> None:
	"""`after_job` hook: appends the job's own monitor line to `logs/monitor.json.log` now, then keeps the file under
	its size cap. The framework's own flush of its Redis list is a job too, so the cap is checked after it."""
	try:
		monitor = getattr(frappe.local, "monitor", None)
		if monitor is None:
			return

		line = json.dumps(monitor.data, sort_keys=True, default=str, separators=(",", ":"))
		with filelock("monitor_flush", is_global=True, timeout=5), open(log_file(), "a") as f:
			f.write(line + "\n")
	except Exception:
		logger.exception(
			"The monitor line could not be written after the job; the scheduler's flush writes it later"
		)

	monitor_log.cap()


def _start(name: str, attributes: dict[str, object]) -> tuple[dict | None, dict[str, frozenset[str]]]:
	try:
		running = _running()
		if running is None:
			return None, {}

		allowed = privacy.allow_list()
		if not privacy.known_name(name, allowed):
			logger.warning(
				"Job item name %r is not on the allow-list; it is not recorded", name[: privacy.MAX_TEXT]
			)
			return None, allowed

		if len(running["items"]) >= MAX_ITEMS:
			if not running["capped"]:
				running["capped"] = True
				logger.warning("The job run has %d items; the items past them are not recorded", MAX_ITEMS)
			return None, allowed

		item = {
			"name": name,
			"start": time.time_ns(),
			"attributes": privacy.clean(name, attributes, allowed),
		}
		running["items"].append(item)
		return item, allowed
	except Exception:
		logger.exception("A job item could not start")
		return None, {}


def _end(item: dict | None, error: BaseException | None) -> None:
	if item is None:
		return

	try:
		item["end"] = time.time_ns()
		item["status"] = "ERROR" if error else "OK"
		if error is not None:
			item["attributes"][ERROR_TYPE] = error_type(error)
	except Exception:
		logger.exception("A job item could not end")


def _running() -> dict | None:
	"""The current job's items (in its monitor line) and whether the cap was hit; `None` with the monitor off or
	outside a background job."""
	trace_id = get_trace_id()
	if not trace_id or not getattr(frappe.local, "job", None):
		return None

	running = getattr(frappe.local, RUNNING, None)
	if running and running["trace_id"] == trace_id:
		return running

	running = {"trace_id": trace_id, "items": [], "capped": False}
	add_data_to_monitor(**{ITEMS_KEY: running["items"]})
	setattr(frappe.local, RUNNING, running)
	return running


def error_type(error: BaseException) -> str:
	"""The error's class, fully qualified as OpenTelemetry's `error.type` asks: never its message."""
	cls = type(error)
	name = cls.__qualname__ if cls.__module__ == "builtins" else f"{cls.__module__}.{cls.__qualname__}"
	return name[: privacy.MAX_TEXT]
