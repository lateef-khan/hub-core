# License: MIT
"""The order cycle of a Supplier Group: how often, on which weekday, counting from which date.

`next_order_date` is the one date rule. The Supplier Group's `validate` hook uses it to fill the read-only
`next_order_date` field, and the daily job that makes the purchase orders will use it again after it
sets `last_order_date`.
"""

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
DAYS_IN_WEEK = 7


def next_order_date(
	every_weeks: int | None, weekday: str | None, start_date: date | None, last_order_date: date | None
) -> date | None:
	"""The next order day, or None when the cycle is not complete.

	The order days are `weekday`, every `every_weeks` weeks, the first one being the first `weekday` on or
	after `start_date`. The answer is the first of them after `last_order_date`, or the first of them when
	there is no last order date.
	"""
	if not every_weeks or every_weeks < 1 or weekday not in WEEKDAYS or not start_date:
		return None
	first = start_date + timedelta(days=(WEEKDAYS.index(weekday) - start_date.weekday()) % DAYS_IN_WEEK)
	if not last_order_date or last_order_date < first:
		return first
	step = every_weeks * DAYS_IN_WEEK
	days_since_first = (last_order_date - first).days
	return first + timedelta(days=(days_since_first // step + 1) * step)


def validate_supplier_group(group, method=None) -> None:
	"""The `validate` hook of Supplier Group: checks the cycle and fills `next_order_date`."""
	every_weeks = group.get("order_every_weeks") or 0
	weekday = group.get("order_weekday")
	start_date = _date(group.get("order_start_date"))
	if every_weeks < 0:
		frappe.throw(_("Order every (weeks) cannot be less than 0."))
	if every_weeks > 0 and not weekday:
		frappe.throw(
			_("Choose the order weekday: the order cycle says every {0} week(s).").format(every_weeks)
		)
	if every_weeks > 0 and not start_date:
		frappe.throw(
			_("Set the order start date: the order cycle says every {0} week(s).").format(every_weeks)
		)
	group.next_order_date = next_order_date(
		every_weeks, weekday, start_date, _date(group.get("last_order_date"))
	)


def _date(value) -> date | None:
	return getdate(value) if value else None
