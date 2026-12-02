# License: MIT
"""The usage rule: an item's daily usage and reorder level and quantity from what left the stock warehouse.

It is the ERP's own rule (the report "Itemwise Recommended Reorder Level", and the help text of the Item's
Auto re-order section) with one company setting added, Safety Days:

    daily usage    = outflow in the window / window days
    reorder level  = daily usage x (lead time days, if Add Lead Time Demand is on, + safety days) + safety stock
    reorder qty    = daily usage x cover days

With safety days at 0 and Add Lead Time Demand on, the level is exactly the ERP's. Plain functions with no
framework in them, so the job (`job.py`) and the tests use the same rule.
"""

from datetime import date, timedelta

from hub_erp.usage.types.item_usage import ItemUsage
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings

# The precision of a Float field in the database. Values are rounded to it so that a value read back
# from the database equals the value worked out, and a second run finds nothing to write.
FLOAT_PRECISION = 9


def window_start(today: date, days: int) -> date:
	"""The first day of a window of `days` days that ends today. Both ends count, as in the ERP's report."""
	return today - timedelta(days=days - 1)


def item_usage(
	outflow: Outflow | None, lead_time_days: float, safety_stock: float, settings: UsageSettings
) -> ItemUsage:
	"""The usage of one item. `outflow` is None when nothing left the stock warehouse in the window.

	The ERP's Item `validate` refuses a row that has a level and no quantity, so a quantity of 0 above a level
	is the level instead. It happens for an item with a safety stock and no usage.
	"""
	daily_usage = outflow.quantity / settings.usage_days if outflow else 0.0
	lead_time = (lead_time_days or 0) if settings.add_lead_time_demand else 0
	reorder_level = daily_usage * (lead_time + settings.safety_days) + (safety_stock or 0)
	reorder_qty = daily_usage * settings.cover_days
	if reorder_qty <= 0 < reorder_level:
		reorder_qty = reorder_level
	return ItemUsage(
		daily_usage=round(daily_usage, FLOAT_PRECISION),
		reorder_level=round(reorder_level, FLOAT_PRECISION),
		reorder_qty=round(reorder_qty, FLOAT_PRECISION),
		usage_from=outflow.first_date if outflow else None,
	)
