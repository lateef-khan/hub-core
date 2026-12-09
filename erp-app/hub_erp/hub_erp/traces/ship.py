"""The nightly job that ships a site's spans of job runs and API calls to its bucket (docs/erp-app/traces-shipping.md).

It rotates the monitor log (monitor_log.py), then works on the closed files only. For each closed file this site has
not recorded yet, it converts the site's job lines and kept request lines (calls.py) to spans (convert.py), one day
at a time, writes each day's Parquet file over the one in the bucket, merged with it (parquet.py), and checks the size
the bucket holds (bucket.py). When every day of the file is in the bucket, it records the file as shipped for this
site. Any other request line is never shipped. Shipping a day again gives the same file.

Then it deletes the closed files that are done:

- A file every site with job lines or API method calls in it has shipped goes at once.
- With no bucket nothing is uploaded, and a file goes after `KEEP_DAYS_NO_BUCKET` days.
- When an upload fails, the file waits for the next night, at most `KEEP_DAYS_FAILING` days. Each failed night writes
  one Error Log, and a file deleted with runs and calls still unshipped writes one more.

The site's outside span log (outside_log.py) goes the same way, with the same days: it is rotated, each span goes into
the day file of the UTC day it starts on, and a closed file is deleted once all its days are in the bucket.
"""

import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta

import frappe
from frappe.utils import get_sites

from hub_erp.traces import calls, monitor_log, outside_log
from hub_erp.traces.bucket import DayFiles, site_day_files
from hub_erp.traces.convert import convert, kept, trace_id
from hub_erp.traces.monitor_log import NO_BUCKET, SHIPPED, ClosedFile
from hub_erp.traces.parquet import day_file

EVERY_METHOD = ("",)

KEEP_DAYS_NO_BUCKET = 2
KEEP_DAYS_FAILING = 7

logger = logging.getLogger(__name__)


def ship() -> None:
	"""The scheduler's entry (hooks.py, `daily_long`)."""
	site = frappe.local.site
	monitor_log.rotate()

	try:
		files = site_day_files()
	except Exception:
		logger.exception(
			"The site's bucket could not be reached; the runs and calls wait in the closed monitor logs"
		)
		frappe.log_error(
			title="Traces: bucket could not be reached",
			message=f"The bucket of {site} could not be reached, so no runs or calls were shipped tonight. They wait in "
			f"the closed monitor logs, at most {KEEP_DAYS_FAILING} days. See the worker log for the cause.",
		)
		ship_site(site, datetime.now(UTC), None, set(get_sites()), failing=True)
		ship_outside(site, datetime.now(UTC), None, failing=True)
		return

	ship_site(site, datetime.now(UTC), files, set(get_sites()))
	ship_outside(site, datetime.now(UTC), files)


def ship_site(
	site: str, now: datetime, files: DayFiles | None, bench_sites: set[str], failing: bool = False
) -> None:
	"""Ships `site`'s kept lines in the closed files to `files` (None: no bucket), then deletes the closed files that
	are done. With `failing`, the site has a bucket that cannot be reached. `bench_sites` are the sites of the bench."""
	failed: set[date] = set()
	sites_in: dict[str, set[str]] = {}
	listed = calls.recorded_methods()

	for closed in monitor_log.closed_files():
		try:
			days, sites_in[closed.path] = _kept_lines(closed, listed)
		except FileNotFoundError:
			continue

		if site in closed.sites():
			continue
		if files is None and not failing:
			closed.record(site, NO_BUCKET)
			continue
		if files is None or now - closed.rotated_at > timedelta(days=KEEP_DAYS_FAILING):
			continue

		not_shipped = {
			day for day, lines in days.get(site, {}).items() if not _ship_day(files, day, lines, listed)
		}
		if not_shipped:
			failed |= not_shipped
		else:
			closed.record(site, SHIPPED)

	if failed:
		_log_failed(site, failed)

	_delete_done(now, sites_in, bench_sites)


def ship_outside(site: str, now: datetime, files: DayFiles | None, failing: bool = False) -> None:
	"""Rotates `site`'s outside span log and ships its closed files to `files` (None: no bucket), then deletes each one
	that is shipped or past its days. With `failing`, the site has a bucket that cannot be reached."""
	outside_log.rotate(site, now)
	failed: set[date] = set()
	dropped = False

	keep_days = KEEP_DAYS_NO_BUCKET if files is None and not failing else KEEP_DAYS_FAILING

	for closed in outside_log.closed_files(site):
		not_shipped = _ship_closed(closed, files) if files is not None else set()
		if not_shipped is None:
			continue
		if files is not None and not not_shipped:
			closed.delete()
			continue
		failed |= not_shipped

		if now - closed.rotated_at > timedelta(days=keep_days):
			closed.delete()
			dropped = dropped or keep_days == KEEP_DAYS_FAILING

	_log_outside(site, failed, dropped)


def _ship_closed(closed: ClosedFile, files: DayFiles) -> set[date] | None:
	"""Ships one closed outside span log by start day, and gives the days it could not ship. None: the file is gone."""
	try:
		days = outside_log.by_day(closed.raw_lines())
	except FileNotFoundError:
		return None

	return {day for day, requests in days.items() if not _ship_requests(files, day, requests)}


def _log_outside(site: str, failed: set[date], dropped: bool) -> None:
	if failed:
		frappe.log_error(
			title="Traces: upload failed",
			message=f"The spans the stack's programs sent to {site} from "
			f"{', '.join(day.isoformat() for day in sorted(failed))} could not be uploaded tonight. They wait in the "
			f"closed outside span logs, at most {KEEP_DAYS_FAILING} days. See the worker log for the cause.",
		)
	if dropped:
		frappe.log_error(
			title="Traces: unshipped outside spans dropped",
			message=f"Spans the stack's programs sent to {site} could not be uploaded in {KEEP_DAYS_FAILING} days, so "
			"their closed outside span logs were deleted.",
		)


def _delete_done(now: datetime, sites_in: dict[str, set[str]], bench_sites: set[str]) -> None:
	unshipped: set[str] = set()

	for closed in monitor_log.closed_files():
		if closed.path not in sites_in:
			continue

		age = now - closed.rotated_at
		recorded = closed.sites()
		sites = sites_in[closed.path] & bench_sites

		if _done(recorded, sites, age):
			monitor_log.delete(closed)
		elif age > timedelta(days=KEEP_DAYS_FAILING):
			unshipped |= {other for other in sites if other not in recorded}
			monitor_log.delete(closed)

	if unshipped:
		frappe.log_error(
			title="Traces: unshipped runs and calls dropped",
			message=f"Job runs and API calls of {', '.join(sorted(unshipped))} could not be uploaded in {KEEP_DAYS_FAILING} days, "
			"so their closed monitor logs were deleted.",
		)


def _done(recorded: dict[str, str], sites: set[str], age: timedelta) -> bool:
	"""Every site the file waits for shipped it, or it is past `KEEP_DAYS_NO_BUCKET` days and every one of them
	recorded it (shipped, or no bucket)."""
	if all(recorded.get(site) == SHIPPED for site in sites):
		return True
	return age > timedelta(days=KEEP_DAYS_NO_BUCKET) and all(site in recorded for site in sites)


def _kept_lines(
	closed: ClosedFile, listed: tuple[str, ...]
) -> tuple[dict[str, dict[date, dict[str, str]]], set[str]]:
	"""The kept lines of each site and UTC day in the file, by trace id (a line written twice is one), and the sites
	the file waits for: each site with a job line or an API method call that is not a 404. Those do not depend on this
	site's `hub_erp_recorded_methods`, since another site's list can keep a call this one does not."""
	sites: dict[str, dict[date, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))
	waits_for: set[str] = set()

	for raw, line in closed.lines():
		if line and kept(line, EVERY_METHOD):
			waits_for.add(line.site)
			if kept(line, listed):
				sites[line.site][line.timestamp.astimezone(UTC).date()][trace_id(line)] = raw

	return sites, waits_for


def _ship_day(files: DayFiles, day: date, lines: dict[str, str], listed: tuple[str, ...]) -> bool:
	return _ship_requests(files, day, convert(lines.values(), listed=listed))


def _ship_requests(files: DayFiles, day: date, requests: Iterable[dict]) -> bool:
	try:
		files.put(day, day_file(requests, files.get(day)))
		return True
	except Exception:
		logger.exception("The spans of %s could not be shipped; they wait in the closed logs", day)
		return False


def _log_failed(site: str, failed: set[date]) -> None:
	frappe.log_error(
		title="Traces: upload failed",
		message=f"The job runs and API calls of {site} from {', '.join(day.isoformat() for day in sorted(failed))} could not be "
		f"uploaded tonight. They wait in the closed monitor logs, at most {KEEP_DAYS_FAILING} days. See the worker "
		"log for the cause.",
	)
