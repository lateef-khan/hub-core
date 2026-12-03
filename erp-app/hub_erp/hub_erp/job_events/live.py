# License: MIT
"""A site's job spans that are not in the bucket yet, for the Job Events page (docs/erp-app/job-events.md).

The page reads the shipped days from the bucket (api.py, `get_day_links`) and adds these, so it shows the last day
too. They are in the live monitor log, and in the closed files this site has not shipped (ship.py). The converter
(convert.py) turns each job line into one OTLP JSON request, as it does for the nightly file. Request lines are never
sent: they carry the visitor's IP address.

The framework flushes its Redis list to the live log every few minutes (`frappe.monitor.flush`), so the newest
minutes may be missing.
"""

import json
from collections.abc import Iterable, Iterator

from hub_erp.job_events import monitor_log
from hub_erp.job_events.convert import JOB, job_request, resource_attributes
from hub_erp.job_events.monitor_log import SHIPPED
from hub_erp.job_events.types.monitor_line import MonitorLine

# The most a reply holds, as compact JSON.
MAX_BYTES = 20 * 1024 * 1024


def unshipped_requests(site: str) -> tuple[list[dict], bool]:
	"""The OTLP JSON requests of `site`'s job lines not shipped yet, oldest first, and whether the reply was cut at
	`MAX_BYTES`. A line in two files is one request."""
	resource = resource_attributes()
	requests: list[dict] = []
	seen: set[str] = set()
	size = 0

	for line in _unshipped_jobs(site):
		if line.uuid in seen:
			continue
		seen.add(line.uuid)

		request = job_request(line, resource)
		size += len(json.dumps(request, separators=(",", ":")))
		if size > MAX_BYTES:
			return requests, True
		requests.append(request)

	return requests, False


def _unshipped_jobs(site: str) -> Iterator[MonitorLine]:
	"""The job lines of `site`, oldest first: the closed files this site has not shipped, then the live file.

	The live file is read first. A rotation in between then shows the same lines in a closed file too, and the
	caller skips a line it has seen, where the other order would lose them."""
	live = list(_site_jobs(monitor_log.live_lines(), site))

	for closed in monitor_log.closed_files():
		if closed.sites().get(site) == SHIPPED:
			continue
		try:
			yield from _site_jobs(closed.raw_lines(), site)
		except FileNotFoundError:
			# Shipped and deleted since the listing: its spans are in the bucket.
			continue

	yield from live


def _site_jobs(raws: Iterable[str], site: str) -> Iterator[MonitorLine]:
	for raw in raws:
		if site not in raw:
			continue
		line = monitor_log.parse(raw)
		if line is not None and line.site == site and line.transaction_type == JOB and line.job is not None:
			yield line
