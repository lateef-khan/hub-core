"""A site's log of the spans the stack's programs send (outside.py), `logs/otlp/<site>.json.log`, and its closed files
(docs/erp-app/traces-outside.md).

Each line is one cleaned OTLP JSON `ExportTraceServiceRequest`. The receive method appends under the site's file lock,
and the nightly job (ship.py) renames the live file under the same lock, ships the closed files, and deletes each one
once it is in the bucket. The log is the site's own, so no other site waits for a file.

`check_size`, an hourly job, rotates the live file early when it grows past `MAX_BYTES`. While the live and the closed
files together are past `CAP_BYTES`, `append` refuses, and the sender keeps its spans and tries again later.
"""

import json
import logging
import os
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import frappe
from frappe.monitor import log_file
from frappe.utils.synchronization import filelock

from hub_erp.traces.monitor_log import STAMP, ClosedFile

FOLDER = "otlp"
SUFFIX = ".json.log"
LOCK = "hub_core_outside_traces"
LOCK_TIMEOUT = 30
MAX_BYTES = 200 * 1024 * 1024
CAP_BYTES = 1024 * 1024 * 1024
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

logger = logging.getLogger(__name__)


class LogFull(Exception):
	"""The site's log is past `CAP_BYTES`."""


def append(site: str, line: str) -> None:
	"""Appends one request, as one line of compact JSON. Raises `LogFull` past the cap."""
	with filelock(LOCK, timeout=LOCK_TIMEOUT):
		if _total(site) >= CAP_BYTES:
			raise LogFull

		os.makedirs(_folder(), exist_ok=True)
		with open(_live(site), "a", encoding="utf-8") as f:
			f.write(line + "\n")


def live_lines(site: str) -> Iterator[str]:
	"""Each line of the live file, as written. Nothing when the file is not there yet."""
	try:
		with open(_live(site), encoding="utf-8", errors="replace") as f:
			yield from f
	except FileNotFoundError:
		return


def rotate(site: str, now: datetime | None = None) -> ClosedFile | None:
	"""Moves the live file into the closed files. None when it is missing or empty."""
	now = now or datetime.now(UTC)
	path = _live(site)

	with filelock(LOCK, timeout=LOCK_TIMEOUT):
		try:
			if os.path.getsize(path) == 0:
				return None
		except FileNotFoundError:
			return None

		closed = ClosedFile(f"{path}.{now:{STAMP}}", now)
		os.rename(path, closed.path)

	return closed


def closed_files(site: str) -> list[ClosedFile]:
	"""The site's closed files, oldest first."""
	prefix = f"{site}{SUFFIX}."
	try:
		names = os.listdir(_folder())
	except FileNotFoundError:
		return []

	files = []
	for name in names:
		if not name.startswith(prefix):
			continue
		try:
			rotated_at = datetime.strptime(name.removeprefix(prefix), STAMP).replace(tzinfo=UTC)
		except ValueError:
			continue
		files.append(ClosedFile(os.path.join(_folder(), name), rotated_at))

	return sorted(files, key=lambda closed: closed.rotated_at)


def requests(raws: Iterator[str]) -> Iterator[dict]:
	"""The requests in a file's lines. A line cut short by a write still going on is skipped."""
	for raw in raws:
		try:
			yield json.loads(raw)
		except ValueError:
			continue


def by_day(raws: Iterator[str]) -> dict[date, list[dict]]:
	"""The spans of a file's lines, as requests, by the UTC day each span starts on."""
	days: dict[date, list[dict]] = defaultdict(list)

	for request in requests(raws):
		for day, part in _split(request).items():
			days[day].append(part)

	return days


def check_size() -> None:
	"""The hourly job (hooks.py): rotates the site's live file when it is past `MAX_BYTES`, and writes an Error Log
	while the log is past `CAP_BYTES`. Never raises."""
	site = frappe.local.site
	try:
		if os.path.getsize(_live(site)) > MAX_BYTES:
			rotate(site)
	except FileNotFoundError:
		pass
	except Exception:
		logger.exception("The outside span log could not be rotated")

	try:
		if _total(site) >= CAP_BYTES:
			frappe.log_error(
				title="Traces: outside span log full",
				message=f"The spans the stack's programs sent to {site} are past {CAP_BYTES // (1024 * 1024)} MB "
				"waiting to be shipped, so new ones are refused. The senders keep them a while, then drop them. "
				"Check the nightly ship's Error Logs.",
			)
	except Exception:
		logger.exception("The outside span log's size could not be checked")


def _split(request: dict) -> dict[date, dict]:
	"""The request cut into one request per UTC start day of its spans, each with its own resource and scope."""
	parts: dict[date, dict] = {}

	for resource_spans in request.get("resourceSpans", []):
		for scope_spans in resource_spans.get("scopeSpans", []):
			for span in scope_spans.get("spans", []):
				day = (EPOCH + timedelta(microseconds=int(span["startTimeUnixNano"]) // 1000)).date()
				part = parts.setdefault(day, {"resourceSpans": []})
				_spans_of(part, resource_spans, scope_spans).append(span)

	return parts


def _spans_of(part: dict, resource_spans: dict, scope_spans: dict) -> list[dict]:
	"""The span list of `part` for this resource and scope, made the first time."""
	if not part["resourceSpans"] or part["resourceSpans"][-1]["resource"] is not resource_spans["resource"]:
		part["resourceSpans"].append({"resource": resource_spans["resource"], "scopeSpans": []})
	scopes = part["resourceSpans"][-1]["scopeSpans"]

	if not scopes or scopes[-1]["scope"] is not scope_spans["scope"]:
		scopes.append({"scope": scope_spans["scope"], "spans": []})
	return scopes[-1]["spans"]


def _total(site: str) -> int:
	total = sum(closed.size() for closed in closed_files(site))
	try:
		return total + os.path.getsize(_live(site))
	except FileNotFoundError:
		return total


def _live(site: str) -> str:
	return os.path.join(_folder(), f"{site}{SUFFIX}")


def _folder() -> str:
	return os.path.join(os.path.dirname(log_file()), FOLDER)
