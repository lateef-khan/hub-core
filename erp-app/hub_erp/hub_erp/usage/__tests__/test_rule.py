# License: MIT

from datetime import date

import pytest

from hub_erp.usage.rule import item_usage, window_start
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings

FIRST_OUTFLOW = date(2026, 5, 1)


def settings(usage_days=180, cover_days=30, safety_days=0, add_lead_time_demand=True) -> UsageSettings:
	return UsageSettings(
		usage_days=usage_days,
		cover_days=cover_days,
		safety_days=safety_days,
		add_lead_time_demand=add_lead_time_demand,
		stock_entry_types=("Material Issue",),
		stock_warehouse=None,
	)


def figures(usage):
	return (usage.daily_usage, usage.reorder_level, usage.reorder_qty)


# The design report's worked example: 120 units left in the window, a lead time of 14 days, today 2026-10-27.


def test_183_days_of_window_cover_and_safety_with_lead_time_off_make_the_level_the_quantity():
	"""A six-month company: 183 days of window, cover and safety days, lead time off. Level = quantity = the 120 that left."""
	usage = item_usage(
		Outflow(120, FIRST_OUTFLOW), 14, 0, settings(183, 183, 183, add_lead_time_demand=False)
	)
	assert figures(usage) == (round(120 / 183, 9), 120, 120)


def test_the_item_safety_stock_is_added_to_the_level_and_not_to_the_quantity():
	usage = item_usage(
		Outflow(120, FIRST_OUTFLOW), 14, 10, settings(183, 183, 183, add_lead_time_demand=False)
	)
	assert figures(usage) == (round(120 / 183, 9), 130, 120)


def test_the_generic_defaults_give_erpnexts_report_level_and_an_order_of_30_days():
	"""The ERP's report: level = average daily outgoing x lead time days + safety stock = 120 / 180 x 14 + 10."""
	usage = item_usage(Outflow(120, FIRST_OUTFLOW), 14, 10, settings())
	assert figures(usage) == (round(120 / 180, 9), 19.333333333, 20)
	assert usage.usage_from == FIRST_OUTFLOW


def test_safety_days_are_days_of_usage_added_to_the_lead_time_days():
	"""120 / 180 a day x (14 lead time days + 7 safety days) = 14."""
	usage = item_usage(Outflow(120, FIRST_OUTFLOW), 14, 0, settings(safety_days=7))
	assert usage.reorder_level == 14


def test_lead_time_demand_off_leaves_the_lead_time_out_of_the_level():
	usage = item_usage(Outflow(120, FIRST_OUTFLOW), 14, 10, settings(add_lead_time_demand=False))
	assert usage.reorder_level == 10


def test_an_item_with_no_lead_time_adds_nothing():
	usage = item_usage(Outflow(120, FIRST_OUTFLOW), None, 0, settings())
	assert usage.reorder_level == 0
	assert usage.reorder_qty == 20


def test_an_item_with_no_outflow_and_no_safety_stock_gets_zero_and_no_start_day():
	usage = item_usage(None, 30, 0, settings())
	assert (figures(usage), usage.usage_from) == ((0, 0, 0), None)


def test_an_item_with_no_outflow_but_a_safety_stock_gets_that_stock_as_level_and_quantity():
	"""The ERP's Item validate refuses a level with no quantity, so the quantity is the level."""
	usage = item_usage(None, 30, 10, settings())
	assert figures(usage) == (0, 10, 10)


@pytest.mark.parametrize(
	("days", "expected"),
	[
		# Both ends count, as in the ERP's report: 2026-04-28 to 2026-10-27 is the report example's 183 days.
		(183, date(2026, 4, 28)),
		(180, date(2026, 5, 1)),
		(1, date(2026, 10, 27)),
		(30, date(2026, 9, 28)),
	],
)
def test_a_window_of_n_days_ends_today_and_starts_n_minus_one_days_before(days, expected):
	assert window_start(date(2026, 10, 27), days) == expected
