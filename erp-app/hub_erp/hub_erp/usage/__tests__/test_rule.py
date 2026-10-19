# License: MIT

from datetime import date

import pytest

from hub_erp.usage.rule import item_usage, months_before
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings


def settings(add_lead_time_demand=False) -> UsageSettings:
	return UsageSettings(
		usage_months=6,
		cover_months=6,
		add_lead_time_demand=add_lead_time_demand,
		stock_entry_types=("Material Issue",),
		stock_warehouse=None,
	)


def test_six_times_the_monthly_average_of_the_past_six_months():
	"""Outflows 30, 20 and 10 in the window: 60 / 6 = 10 a month, 6 x 10 = 60 to order and to reorder at."""
	usage = item_usage(Outflow(60, date(2026, 5, 1)), 0, settings())
	assert (usage.monthly_usage, usage.reorder_level, usage.reorder_qty, usage.usage_from) == (
		10,
		60,
		60,
		date(2026, 5, 1),
	)


def test_lead_time_demand_raises_the_level_by_the_usage_of_the_lead_time_days_when_it_is_on():
	"""30.44 lead time days are one month, so one more month of 10 in the level. The quantity stays 60."""
	on = item_usage(Outflow(60, date(2026, 5, 1)), 30.44, settings(add_lead_time_demand=True))
	assert (on.reorder_level, on.reorder_qty) == (70, 60)
	off = item_usage(Outflow(60, date(2026, 5, 1)), 30.44, settings())
	assert (off.reorder_level, off.reorder_qty) == (60, 60)


def test_an_item_with_no_outflow_gets_zero_and_no_start_day():
	usage = item_usage(None, 30, settings(add_lead_time_demand=True))
	assert (usage.monthly_usage, usage.reorder_level, usage.reorder_qty, usage.usage_from) == (0, 0, 0, None)


def test_an_item_with_no_lead_time_adds_nothing():
	usage = item_usage(Outflow(60, date(2026, 5, 1)), None, settings(add_lead_time_demand=True))
	assert usage.reorder_level == 60


@pytest.mark.parametrize(
	("day", "months", "expected"),
	[
		(date(2026, 10, 19), 6, date(2026, 4, 19)),
		(date(2026, 3, 31), 1, date(2026, 2, 28)),
		(date(2026, 2, 15), 3, date(2025, 11, 15)),
		(date(2026, 1, 31), 12, date(2025, 1, 31)),
	],
)
def test_months_before_clamps_to_the_last_day_of_a_shorter_month(day, months, expected):
	assert months_before(day, months) == expected
