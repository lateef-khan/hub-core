# License: MIT
"""The usage rule: an item's monthly usage and order point from what left the stock warehouse.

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
	"""The usage of one item. `outflow` is None when nothing left the stock warehouse in the window."""
	if outflow is None:
		return ItemUsage(monthly_usage=0.0, order_point=0.0, usage_from=None)
	monthly_usage = outflow.quantity / settings.usage_months
	order_point = settings.cover_months * monthly_usage
	if settings.add_lead_time_demand:
		order_point += monthly_usage * (lead_time_days or 0) / DAYS_IN_MONTH
	return ItemUsage(
		monthly_usage=round(monthly_usage, FLOAT_PRECISION),
		order_point=round(order_point, FLOAT_PRECISION),
		usage_from=outflow.first_date,
	)
