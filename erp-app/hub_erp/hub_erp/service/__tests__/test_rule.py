# License: MIT

from datetime import date
from types import SimpleNamespace

import pytest

from hub_erp.service import rule


def row(name, start, parts_end=None, labor_end=None, customer=None):
	return SimpleNamespace(
		name=name, start_date=start, parts_end_date=parts_end, labor_end_date=labor_end, customer=customer
	)


# A unit sold on 2026-01-01 with a one-year warranty, and a plan sold with it that covers it for two years in all.
STANDARD = row("WC-1", date(2026, 1, 1), date(2027, 1, 1), date(2026, 4, 1), "Acme")
PLAN = row("WC-2", date(2026, 1, 1), date(2028, 1, 1), None, "Acme")


@pytest.mark.parametrize(
	("item", "expected"),
	[
		({"warranty_period": "365"}, (365, 365)),
		({"warranty_period": "365", "warranty_labor_period": "90"}, (365, 90)),
		({"warranty_period": "365", "warranty_labor_period": "0"}, (365, None)),
		({"warranty_period": "365", "warranty_labor_period": " "}, (365, 365)),
		({"warranty_period": "1 year"}, (None, None)),
		({"warranty_period": None}, (None, None)),
		({"warranty_period": "30", "plan_parts_period": 730}, (30, 30)),
		({"is_warranty_plan": 1, "warranty_period": "30", "plan_parts_period": 730}, (730, 730)),
		({"is_warranty_plan": 1, "plan_parts_period": 730, "plan_labor_period": "365"}, (730, 365)),
	],
)
def test_an_item_gives_parts_and_labor_days(item, expected):
	periods = rule.periods_of(item)
	assert (periods.parts_days, periods.labor_days) == expected


def test_an_item_with_no_period_gives_no_coverage():
	assert not rule.periods_of({"warranty_period": "0"}).any
	assert rule.periods_of({"warranty_period": "1"}).any


def test_days_are_counted_from_the_start_date():
	assert rule.end_date(date(2026, 1, 31), 30) == date(2026, 3, 2)
	assert rule.end_date(date(2026, 1, 31), None) is None


def test_the_unit_is_covered_until_the_latest_end_date_not_the_sum():
	on_day = date(2027, 6, 1)
	answer = rule.answer([STANDARD, PLAN], on_day)
	assert answer.parts_covered_until == date(2028, 1, 1)
	assert answer.parts_covered
	assert answer.coverages == ("WC-2",)


def test_labor_and_parts_end_on_their_own_dates():
	answer = rule.answer([STANDARD], date(2026, 6, 1))
	assert (answer.parts_covered, answer.labor_covered) == (True, False)
	assert answer.labor_covered_until == date(2026, 4, 1)


def test_the_last_day_is_covered_and_the_next_is_not():
	assert rule.answer([STANDARD], date(2027, 1, 1)).parts_covered
	assert not rule.answer([STANDARD], date(2027, 1, 2)).parts_covered


def test_a_coverage_that_has_not_started_does_not_count():
	later = row("WC-3", date(2026, 7, 1), date(2027, 7, 1), date(2027, 7, 1))
	assert rule.answer([later], date(2026, 6, 1)).coverages == ()
	assert rule.answer([later], date(2026, 6, 1)).parts_covered_until is None


def test_a_unit_with_no_coverage_is_not_covered():
	answer = rule.answer([], date(2026, 6, 1))
	assert (answer.parts_covered, answer.labor_covered, answer.coverages) == (False, False, ())


def test_the_serial_no_copy_is_the_latest_end_date_and_the_newest_customer():
	resold = row("WC-4", date(2026, 9, 1), date(2027, 9, 1), date(2027, 9, 1), "Beta")
	stamp = rule.stamp([STANDARD, resold])
	assert stamp.warranty_expiry_date == date(2027, 9, 1)
	assert stamp.customer == "Beta"


def test_a_coverage_with_no_customer_leaves_the_customer_alone():
	stamp = rule.stamp([row("WC-5", date(2026, 1, 1), date(2027, 1, 1))])
	assert stamp.customer is None


def test_the_copy_of_no_coverage_has_no_date():
	assert rule.stamp([]).warranty_expiry_date is None


def test_coverage_is_active_until_the_later_end_date_has_passed():
	assert rule.status_of(date(2026, 1, 1), date(2026, 3, 1), date(2026, 3, 1)) == rule.ACTIVE
	assert rule.status_of(date(2026, 1, 1), date(2026, 3, 1), date(2026, 3, 2)) == rule.EXPIRED


@pytest.mark.parametrize(
	("item", "expected"),
	[
		({"has_serial_no": 1}, True),
		({"warranty_period": "365"}, True),
		({"warranty_labor_period": "90"}, True),
		({"warranty_period": "1 year"}, False),
		({"warranty_period": "0"}, False),
		({}, False),
		({"has_serial_no": 1, "disabled": 1}, False),
		({"has_serial_no": 1, "has_variants": 1}, False),
		({"has_serial_no": 1, "is_warranty_plan": 1}, False),
		({"is_warranty_plan": 1, "plan_parts_period": 730}, False),
		({"warranty_period": "365", "disabled": 1}, False),
	],
)
def test_an_item_that_gives_a_warranty_or_has_serials_is_registrable_unless_off_or_a_template_or_a_plan(
	item, expected
):
	assert rule.is_registrable(item) is expected
