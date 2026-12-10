"""A site's spans that are not in the bucket yet, for the Traces page (docs/erp-app/traces.md).

The page reads the shipped days from the bucket (api.py, `get_day_links`) and adds these, so it shows the last day
too. The spans of job runs and API calls are in the live monitor log, and in the closed files this site has not shipped
(ship.py). The converter (convert.py) turns each job line, and each request line it keeps (calls.py), into one OTLP
JSON request, as it does for the nightly file. Any other request line is never sent, and a kept one never with the
caller's IP address. The spans the stack's programs sent are in the site's outside span log (outside_log.py), already
cleaned, and come after them.

The framework flushes its Redis list to the live log every few minutes (`frappe.monitor.flush`), so the newest
minutes may be missing.
"""

import json
from collections.abc import Iterable, Iterator

from hub_erp.traces import calls, monitor_log, outside_log
from hub_erp.traces.convert import kept, line_request, resource_attributes, trace_id
from hub_erp.traces.monitor_log import SHIPPED
from hub_erp.traces.types.monitor_line import MonitorLine

MAX_BYTES = 20 * 1024 * 1024


def unshipped_requests(site: str) -> tuple[list[dict], bool]:
	"""The OTLP JSON requests of `site`'s kept lines not shipped yet, oldest first, then those of its outside spans,
	and whether the reply was cut at `MAX_BYTES`. A line in two files is one request, and a span sent twice is one
	span."""
	resource = resource_attributes()
	listed = calls.recorded_methods()
	requests: list[dict] = []
	seen: set[str] = set()
	size = 0

	for line in _unshipped(site, listed):
		if trace_id(line) in seen:
			continue
		seen.add(trace_id(line))

		request = line_request(line, resource)
		size += len(json.dumps(request, separators=(",", ":")))
		if size > MAX_BYTES:
			return requests, True
		requests.append(request)

	spans: set[tuple[str, str]] = set()
	for request in outside_log.requests(_outside_unshipped(site)):
		request = _new_spans(request, spans)
		if not request["resourceSpans"]:
			continue

		size += len(json.dumps(request, separators=(",", ":")))
		if size > MAX_BYTES:
			return requests, True
		requests.append(request)

	return requests, False


def _outside_unshipped(site: str) -> Iterator[str]:
	"""The lines of `site`'s outside span log, oldest first: its closed files, then the live file. The live file is
	read first, for the reason `_unshipped` gives."""
	live = list(outside_log.live_lines(site))

	for closed in outside_log.closed_files(site):
		try:
			yield from closed.raw_lines()
		except FileNotFoundError:
			continue

	yield from live


def _new_spans(request: dict, seen: set[tuple[str, str]]) -> dict:
	"""The request with only the spans not in `seen`, which it adds them to. Alloy sends a batch again when an answer
	is late, so a span can be in the log twice."""
	resource_spans = []

	for resource in request.get("resourceSpans", []):
		scopes = []
		for scope in resource.get("scopeSpans", []):
			spans = [span for span in scope.get("spans", []) if (span["traceId"], span["spanId"]) not in seen]
			seen.update((span["traceId"], span["spanId"]) for span in spans)
			if spans:
				scopes.append({**scope, "spans": spans})
		if scopes:
			resource_spans.append({**resource, "scopeSpans": scopes})

	return {"resourceSpans": resource_spans}


def _unshipped(site: str, listed: tuple[str, ...]) -> Iterator[MonitorLine]:
	"""The kept lines of `site`, oldest first: the closed files this site has not shipped, then the live file.

	The live file is read first. A rotation in between then shows the same lines in a closed file too, and the
	caller skips a line it has seen, where the other order would lose them."""
	live = list(_site_lines(monitor_log.live_lines(), site, listed))

	for closed in monitor_log.closed_files():
		if closed.sites().get(site) == SHIPPED:
			continue
		try:
			yield from _site_lines(closed.raw_lines(), site, listed)
		except FileNotFoundError:
			continue

	yield from live


def _site_lines(raws: Iterable[str], site: str, listed: tuple[str, ...]) -> Iterator[MonitorLine]:
	for raw in raws:
		if site not in raw:
			continue
		line = monitor_log.parse(raw)
		if line is not None and line.site == site and kept(line, listed):
			yield line
