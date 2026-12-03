# License: MIT
"""The calls behind the Job Events page: a site's job spans, as the page reads them (docs/erp-app/job-events.md).

Only a user who may open the Job Events page may ask: the page's own roles (System Manager, shipped), and any role a
company adds for the page in Role Permission for Page and Report (the framework's Custom Role). The page loads the shipped days from the bucket and the spans not yet shipped from
here, and merges them in the browser:

- `get_day_links`: a link, valid for 5 minutes, to each day file of this site that the bucket has in a range of at
  most 92 days.
- `get_live_events`: this site's job spans not shipped yet, as OTLP JSON requests (live.py).

A reply never holds a bucket key or a secret by itself: a link is the one thing that names the bucket's file, as a
link must.
"""

import logging
from datetime import date

import frappe
from frappe import _
from pydantic import ValidationError

from hub_erp.job_events import live
from hub_erp.job_events.bucket import failure, site_day_files
from hub_erp.job_events.types.day_range import DayRange

# The Desk page (hub_erp/page/job_events/) whose roles say who may ask.
PAGE = "job-events"
# The most days one call lists.
MAX_DAYS = 92

logger = logging.getLogger(__name__)


@frappe.whitelist()
def get_day_links(from_date: str, to_date: str) -> dict:
	"""`{"has_bucket": bool, "days": [{"day": "YYYY-MM-DD", "url": <link>}]}`: the days from `from_date` to `to_date`,
	both included, that have a file in the site's bucket, oldest first. A day with no file is left out. With no bucket,
	`has_bucket` is false and `days` is empty."""
	_check_access()
	first, last = _checked_range(from_date, to_date)

	try:
		files = site_day_files()
		if files is None:
			return {"has_bucket": False, "days": []}
		days = [{"day": day.isoformat(), "url": files.link(day)} for day in files.days(first, last)]
	except Exception as error:  # noqa: BLE001 - what is logged is the error's code only, never its message
		logger.warning("The job event day files could not be listed (%s)", failure(error))
		frappe.throw(
			_("The bucket could not be read. Try again, or ask an administrator."), frappe.ValidationError
		)

	return {"has_bucket": True, "days": days}


@frappe.whitelist()
def get_live_events() -> dict:
	"""`{"requests": [...], "truncated": bool}`: this site's job spans not shipped yet, oldest first, as OTLP JSON
	`ExportTraceServiceRequest`s, one per job run. Past 20 MB the reply stops and `truncated` is true."""
	_check_access()
	requests, truncated = live.unshipped_requests(frappe.local.site)
	return {"requests": requests, "truncated": truncated}


def _check_access() -> None:
	if not frappe.get_doc("Page", PAGE).is_permitted():
		frappe.throw(_("You may not open Job Events."), frappe.PermissionError)


def _checked_range(from_date: str, to_date: str) -> tuple[date, date]:
	try:
		days = DayRange(from_date=from_date, to_date=to_date)
	except ValidationError:
		frappe.throw(_("Give both dates as YYYY-MM-DD."), frappe.ValidationError)

	if days.to_date < days.from_date:
		frappe.throw(_("The end date must not be before the start date."), frappe.ValidationError)
	if (days.to_date - days.from_date).days + 1 > MAX_DAYS:
		frappe.throw(_("Ask for at most {0} days at a time.").format(MAX_DAYS), frappe.ValidationError)

	return days.from_date, days.to_date
