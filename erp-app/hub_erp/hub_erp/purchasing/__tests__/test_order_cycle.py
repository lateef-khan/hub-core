# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import order_cycle as module

# 2026-10-19 is a Monday.
MONDAY = date(2026, 10, 19)


@pytest.mark.parametrize(
	("every_weeks", "weekday", "start", "last", "expected"),
	[
		(1, "Monday", MONDAY, None, date(2026, 10, 19)),
		(1, "Monday", MONDAY, date(2026, 10, 19), date(2026, 10, 26)),
		(2, "Wednesday", MONDAY, None, date(2026, 10, 21)),
		(2, "Wednesday", MONDAY, date(2026, 10, 21), date(2026, 11, 4)),
		(3, "Monday", MONDAY, date(2026, 10, 19), date(2026, 11, 9)),
		# a last order between two order days: the next one is not before it
		(2, "Wednesday", MONDAY, date(2026, 10, 28), date(2026, 11, 4)),
		(2, "Wednesday", MONDAY, date(2026, 11, 4), date(2026, 11, 18)),
		# a last order before the first order day: the first one
		(2, "Wednesday", MONDAY, date(2026, 10, 1), date(2026, 10, 21)),
		# a start date that is already the order weekday
		(2, "Sunday", date(2026, 10, 25), None, date(2026, 10, 25)),
	],
)
def test_the_next_order_day_follows_the_cycle(every_weeks, weekday, start, last, expected):
	assert module.next_order_date(every_weeks, weekday, start, last) == expected


@pytest.mark.parametrize(
	("every_weeks", "weekday", "start"),
	[
		(None, "Monday", MONDAY),
		(0, "Monday", MONDAY),
		(1, None, MONDAY),
		(1, "Monday", None),
	],
)
def test_an_incomplete_cycle_has_no_next_order_day(every_weeks, weekday, start):
	assert module.next_order_date(every_weeks, weekday, start, None) is None


def group(**values):
	fields = {
		"order_every_weeks": None,
		"order_weekday": None,
		"order_start_date": None,
		"last_order_date": None,
		"next_order_date": "stale",
	}
	fields.update(values)
	return SimpleNamespace(get=fields.get, **fields)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
	):
		frappe.throw.side_effect = Exception("thrown")
		yield frappe


def test_saving_a_group_fills_its_next_order_day(site):
	saved = group(
		order_every_weeks=2,
		order_weekday="Wednesday",
		order_start_date="2026-10-19",
		last_order_date="2026-10-21",
	)
	module.validate_supplier_group(saved)
	assert saved.next_order_date == date(2026, 11, 4)


def test_a_group_with_no_cycle_has_an_empty_next_order_day(site):
	saved = group()
	module.validate_supplier_group(saved)
	assert saved.next_order_date is None
	site.throw.assert_not_called()


@pytest.mark.parametrize(
	"values",
	[
		{"order_every_weeks": 1, "order_start_date": "2026-10-19"},
		{"order_every_weeks": 1, "order_weekday": "Monday"},
		{"order_every_weeks": -1},
	],
)
def test_a_cycle_needs_its_weekday_and_start_date(site, values):
	with pytest.raises(Exception, match="thrown"):
		module.validate_supplier_group(group(**values))
