# License: MIT
"""The work items of a job run or an API call, recorded in its line of the framework's monitor (docs/erp-app/traces.md).

The framework's monitor (`frappe.monitor`, on with `monitor: 1`) writes one line per background job run: its method,
start, duration, queue wait and, when it failed, the exception's class; and one line per request. `record_item` adds
the items to that line as it goes, through the monitor's own `add_data_to_monitor`, so the items done before a crash
are in the line too. The framework's `after_job` and `after_request` hooks (`monitor.stop`) put the line in a Redis
list, and the framework's own scheduled flush (`frappe.monitor.flush`) appends that list to `logs/monitor.json.log`
every few minutes.

Nothing here raises into the job or the call. With the monitor off, or outside a background job and an API method call
(`/api/method/<name>`, calls.py), an item is not recorded.
"""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

import frappe
from frappe.monitor import add_data_to_monitor, get_trace_id

from hub_erp.traces import calls, privacy
from hub_erp.traces.names import ERROR_TYPE, ITEMS_KEY

# The items one job run or call records at most. The line waits in Redis, so it is kept small. Past the cap the items are
# not recorded; the first one is logged.
MAX_ITEMS = 1000
# Where the current run's or call's items wait, on `frappe.local`: the monitor's trace id, the list in its line and whether the
# cap was hit.
RUNNING = "hub_erp_job_items"

logger = logging.getLogger(__name__)


class JobItem:
	"""The item a `record_item` block gets. Its attributes pass the allow-list (privacy.py)."""

	def __init__(self, name: str, attributes: dict, allowed: dict[str, frozenset[str]]):
		self._name = name
		self._attributes = attributes
		self._allowed = allowed

	def set_attributes(self, attributes: dict[str, object]) -> None:
		try:
			self._attributes.update(privacy.clean(self._name, attributes, self._allowed))
		except Exception:
			logger.exception("An item attribute could not be set")

	def set_attribute(self, key: str, value: object) -> None:
		self.set_attributes({key: value})


@contextmanager
def record_item(name: str, attributes: dict[str, object] | None = None) -> Iterator[JobItem]:
	"""Records the block as one item named `name`, a name on the allow-list, in the monitor line of the current job run
	or API call.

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


# The old name. SpiritAI still imports it.
job_item = record_item


def _start(name: str, attributes: dict[str, object]) -> tuple[dict | None, dict[str, frozenset[str]]]:
	try:
		running = _running()
		if running is None:
			return None, {}

		allowed = privacy.allow_list()
		if not privacy.known_name(name, allowed):
			logger.warning(
				"Item name %r is not on the allow-list; it is not recorded", name[: privacy.MAX_TEXT]
			)
			return None, allowed

		if len(running["items"]) >= MAX_ITEMS:
			if not running["capped"]:
				running["capped"] = True
				logger.warning(
					"The run or call has %d items; the items past them are not recorded", MAX_ITEMS
				)
			return None, allowed

		item = {
			"name": name,
			"start": time.time_ns(),
			"attributes": privacy.clean(name, attributes, allowed),
		}
		running["items"].append(item)
		return item, allowed
	except Exception:
		logger.exception("An item could not start")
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
		logger.exception("An item could not end")


def _running() -> dict | None:
	"""The current run's or call's items (in its monitor line) and whether the cap was hit; `None` with the monitor off
	or outside a background job and an API method call."""
	trace_id = get_trace_id()
	if not trace_id or not (getattr(frappe.local, "job", None) or _in_an_api_call()):
		return None

	running = getattr(frappe.local, RUNNING, None)
	if running and running["trace_id"] == trace_id:
		return running

	running = {"trace_id": trace_id, "items": [], "capped": False}
	add_data_to_monitor(**{ITEMS_KEY: running["items"]})
	setattr(frappe.local, RUNNING, running)
	return running


def _in_an_api_call() -> bool:
	request = getattr(frappe.local, "request", None)
	return request is not None and calls.method_name(request.path) is not None


def error_type(error: BaseException) -> str:
	"""The error's class, fully qualified as OpenTelemetry's `error.type` asks: never its message."""
	cls = type(error)
	name = cls.__qualname__ if cls.__module__ == "builtins" else f"{cls.__module__}.{cls.__qualname__}"
	return name[: privacy.MAX_TEXT]
