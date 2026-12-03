# License: MIT
"""The nightly job that ships a site's job spans to its bucket (docs/erp-app/job-events-shipping.md).

It rotates the monitor log (monitor_log.py), then works on the closed files only. For each closed file this site has
not recorded yet, it converts the site's job lines to spans (convert.py), one day at a time, writes each day's Parquet
file over the one in the bucket, merged with it (parquet.py), and checks the size the bucket holds (bucket.py). When
every day of the file is in the bucket, it records the file as shipped for this site. Request lines are never shipped.
Shipping a day again gives the same file.

Then it deletes the closed files that are done:

- A file every site with job lines in it has shipped goes at once.
- With no bucket nothing is uploaded, and a file goes after `KEEP_DAYS_NO_BUCKET` days.
- When an upload fails, the file waits for the next night, at most `KEEP_DAYS_FAILING` days. Each failed night writes
  one Error Log, and a file deleted with job runs still unshipped writes one more.
"""

import logging
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

import frappe
from frappe.utils import get_sites

from hub_erp.job_events import monitor_log
from hub_erp.job_events.bucket import DayFiles, site_day_files
from hub_erp.job_events.convert import JOB, convert
from hub_erp.job_events.monitor_log import NO_BUCKET, SHIPPED, ClosedFile
from hub_erp.job_events.parquet import day_file

# How long a closed file is kept with no bucket, and while the uploads fail.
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
			"The site's bucket could not be reached; the job lines wait in the closed monitor logs"
		)
		frappe.log_error(
			title="Job events: bucket could not be reached",
			message=f"The bucket of {site} could not be reached, so no job runs were shipped tonight. They wait in "
			f"the closed monitor logs, at most {KEEP_DAYS_FAILING} days. See the worker log for the cause.",
		)
		ship_site(site, datetime.now(UTC), None, set(get_sites()), failing=True)
		return

	ship_site(site, datetime.now(UTC), files, set(get_sites()))


def ship_site(
	site: str, now: datetime, files: DayFiles | None, bench_sites: set[str], failing: bool = False
) -> None:
	"""Ships `site`'s job lines in the closed files to `files` (None: no bucket), then deletes the closed files that
	are done. With `failing`, the site has a bucket that cannot be reached. `bench_sites` are the sites of the bench."""
	failed: set[date] = set()
	sites_in: dict[str, set[str]] = {}

	for closed in monitor_log.closed_files():
		try:
			days = _job_lines(closed)
		except FileNotFoundError:
			continue
		sites_in[closed.path] = set(days)

		if site in closed.sites():
			continue
		if files is None and not failing:
			closed.record(site, NO_BUCKET)
			continue
		if files is None or now - closed.rotated_at > timedelta(days=KEEP_DAYS_FAILING):
			continue

		not_shipped = {day for day, lines in days.get(site, {}).items() if not _ship_day(files, day, lines)}
		if not_shipped:
			failed |= not_shipped
		else:
			closed.record(site, SHIPPED)

	if failed:
		_log_failed(site, failed)

	_delete_done(now, sites_in, bench_sites)


def _delete_done(now: datetime, sites_in: dict[str, set[str]], bench_sites: set[str]) -> None:
	unshipped: set[str] = set()

	for closed in monitor_log.closed_files():
		# A file closed after this run read the closed files (another site's rotation, or the hourly check) has not
		# been read for its sites yet: it waits for the next run.
		if closed.path not in sites_in:
			continue

		age = now - closed.rotated_at
		recorded = closed.sites()
		# A site no longer on the bench can never ship its lines.
		sites = sites_in[closed.path] & bench_sites

		if _done(recorded, sites, age):
			monitor_log.delete(closed)
		elif age > timedelta(days=KEEP_DAYS_FAILING):
			unshipped |= {other for other in sites if other not in recorded}
			monitor_log.delete(closed)

	if unshipped:
		frappe.log_error(
			title="Job events: unshipped job runs dropped",
			message=f"Job runs of {', '.join(sorted(unshipped))} could not be uploaded in {KEEP_DAYS_FAILING} days, "
			"so their closed monitor logs were deleted.",
		)


def _done(recorded: dict[str, str], sites: set[str], age: timedelta) -> bool:
	"""Every site with job lines in the file shipped it, or it is past `KEEP_DAYS_NO_BUCKET` days and every one of them
	recorded it (shipped, or no bucket)."""
	if all(recorded.get(site) == SHIPPED for site in sites):
		return True
	return age > timedelta(days=KEEP_DAYS_NO_BUCKET) and all(site in recorded for site in sites)


def _job_lines(closed: ClosedFile) -> dict[str, dict[date, dict[str, str]]]:
	"""The job lines of each site and UTC day in the file, by uuid (a line written twice is one)."""
	sites: dict[str, dict[date, dict[str, str]]] = defaultdict(lambda: defaultdict(dict))

	for raw, line in closed.lines():
		if line and line.transaction_type == JOB and line.job is not None:
			sites[line.site][line.timestamp.astimezone(UTC).date()][line.uuid] = raw

	return sites


def _ship_day(files: DayFiles, day: date, lines: dict[str, str]) -> bool:
	try:
		files.put(day, day_file(convert(lines.values()), files.get(day)))
		return True
	except Exception:
		logger.exception(
			"The job spans of %s could not be shipped; they wait in the closed monitor logs", day
		)
		return False


def _log_failed(site: str, failed: set[date]) -> None:
	frappe.log_error(
		title="Job events: upload failed",
		message=f"The job runs of {site} from {', '.join(day.isoformat() for day in sorted(failed))} could not be "
		f"uploaded tonight. They wait in the closed monitor logs, at most {KEEP_DAYS_FAILING} days. See the worker "
		"log for the cause.",
	)
