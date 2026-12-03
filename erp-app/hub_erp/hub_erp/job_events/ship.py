# License: MIT
"""The nightly job that ships a site's job spans to its bucket and cleans the monitor log (docs/erp-app/job-events.md).

For each closed day (a UTC day before today) that has job lines of this site in `logs/monitor.json.log`, it converts
them to spans (convert.py), writes the day's Parquet file over the one in the bucket, merged with it (parquet.py), and
checks the size the bucket holds (bucket.py). Only then does it take those lines out of the file (monitor_log.py).
Shipping a day again gives the same file.

The same pass drops every request line (they hold the visitor's IP address) and what is too old to keep:

- With no bucket, nothing is uploaded, and the site's job lines are kept for today and yesterday.
- When an upload fails, the day waits in the file for the next night, at most `KEEP_DAYS_FAILING` days. Each failed
  night writes one Error Log. Older days are dropped, with one more Error Log.

The lines of the bench's other sites stay: each site's own job ships them.
"""

import logging
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

import frappe

from hub_erp.job_events import monitor_log
from hub_erp.job_events.bucket import DayFiles, site_day_files
from hub_erp.job_events.convert import JOB, convert
from hub_erp.job_events.parquet import day_file
from hub_erp.job_events.types.monitor_line import MonitorLine

# The days of job lines the file keeps (today included) with no bucket, and while the uploads fail.
KEEP_DAYS_NO_BUCKET = 2
KEEP_DAYS_FAILING = 7

logger = logging.getLogger(__name__)


def ship() -> None:
	"""The scheduler's entry (hooks.py, `daily_long`)."""
	monitor_log.cap()

	try:
		files = site_day_files()
	except Exception:
		logger.exception("The site's bucket could not be reached; the job lines wait in the monitor log")
		frappe.log_error(
			title="Job events: bucket could not be reached",
			message=f"The bucket of {frappe.local.site} could not be reached, so no job runs were shipped tonight. "
			f"They wait in the monitor log, at most {KEEP_DAYS_FAILING} days. See the worker log for the cause.",
		)
		ship_site(frappe.local.site, _today(), None, failing=True)
		return

	ship_site(frappe.local.site, _today(), files)


def ship_site(site: str, today: date, files: DayFiles | None, failing: bool = False) -> None:
	"""Ships `site`'s closed days to `files` (None: no bucket), then cleans the monitor log. With `failing`, the site
	has a bucket that cannot be reached."""
	has_bucket = files is not None or failing
	oldest = today - timedelta(days=(KEEP_DAYS_FAILING if has_bucket else KEEP_DAYS_NO_BUCKET) - 1)
	shipped: set[str] = set()
	waiting: list[date] = []

	if files is not None:
		for day, lines in sorted(_closed_days(site, today).items()):
			if _ship_day(files, day, lines):
				shipped.update(lines)
			elif day >= oldest:
				waiting.append(day)

	if waiting:
		_log_failed(site, waiting)

	too_old: list[str] = []

	monitor_log.rewrite(lambda line: _keep(line, site, shipped, oldest, too_old))

	if has_bucket and too_old:
		_log_too_old(site, oldest, too_old)


def _keep(line: MonitorLine | None, site: str, shipped: set[str], oldest: date, too_old: list[str]) -> bool:
	"""Whether the monitor log keeps `line`. A job line of `site` older than `oldest` is added to `too_old`."""
	if line is None or line.transaction_type != JOB:
		return False
	if line.site != site:
		return True
	if line.uuid in shipped:
		return False
	if _day(line) < oldest:
		too_old.append(line.uuid)
		return False
	return True


def _log_failed(site: str, failed: list[date]) -> None:
	frappe.log_error(
		title="Job events: upload failed",
		message=f"The job runs of {site} from {', '.join(day.isoformat() for day in failed)} could not be uploaded "
		f"tonight. They wait in the monitor log, at most {KEEP_DAYS_FAILING} days. See the worker log for the cause.",
	)


def _log_too_old(site: str, oldest: date, too_old: list[str]) -> None:
	frappe.log_error(
		title="Job events: unshipped job runs dropped",
		message=f"{len(set(too_old))} job runs of {site} from before {oldest.isoformat()} could not be uploaded "
		f"in {KEEP_DAYS_FAILING} days, so they were dropped from the monitor log.",
	)


def _closed_days(site: str, today: date) -> dict[date, dict[str, str]]:
	"""The site's job lines of each day before `today`, by uuid (a line the job and the scheduler both wrote is one)."""
	days: dict[date, dict[str, str]] = defaultdict(dict)

	for raw, line in monitor_log.lines():
		if line and line.transaction_type == JOB and line.site == site and _day(line) < today:
			days[_day(line)][line.uuid] = raw

	return days


def _ship_day(files: DayFiles, day: date, lines: dict[str, str]) -> bool:
	try:
		files.put(day, day_file(convert(lines.values()), files.get(day)))
		return True
	except Exception:
		logger.exception("The job spans of %s could not be shipped; they wait in the monitor log", day)
		return False


def _day(line: MonitorLine) -> date:
	return line.timestamp.astimezone(UTC).date()


def _today() -> date:
	return datetime.now(UTC).date()
