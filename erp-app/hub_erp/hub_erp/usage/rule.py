# License: MIT
"""The usage rule: an item's monthly usage and reorder level and quantity from what left the stock warehouse.

Plain functions with no Frappe in them, so the job (`job.py`) and the tests use the same rule.
"""

import calendar
from datetime import date

from hub_erp.usage.types.item_usage import ItemUsage
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings

# The days in a month that turn a lead time in days into months. Odoo 19 uses 365.25 / 12.
DAYS_IN_MONTH = 30.44
# The precision of a Float field in the database. Values are rounded to it so that a value read back
# from the database equals the value worked out, and a second run finds nothing to write.
FLOAT_PRECISION = 9


def months_before(day: date, months: int) -> date:
	"""The day `months` months before `day`. A day the month lacks becomes the month's last day."""
	index = day.year * 12 + day.month - 1 - months
	year, month = divmod(index, 12)
	month += 1
	return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def item_usage(outflow: Outflow | None, lead_time_days: float, settings: UsageSettings) -> ItemUsage:
	"""The usage of one item. `outflow` is None when nothing left the stock warehouse in the window.

	The reorder quantity is `cover_months` of usage. The reorder level is the same, plus the usage during
	the lead time when `add_lead_time_demand` is on.
	"""
	if outflow is None:
		return ItemUsage(monthly_usage=0.0, reorder_level=0.0, reorder_qty=0.0, usage_from=None)
	monthly_usage = outflow.quantity / settings.usage_months
	reorder_qty = settings.cover_months * monthly_usage
	reorder_level = reorder_qty
	if settings.add_lead_time_demand:
		reorder_level += monthly_usage * (lead_time_days or 0) / DAYS_IN_MONTH
	return ItemUsage(
		monthly_usage=round(monthly_usage, FLOAT_PRECISION),
		reorder_level=round(reorder_level, FLOAT_PRECISION),
		reorder_qty=round(reorder_qty, FLOAT_PRECISION),
		usage_from=outflow.first_date,
	)
