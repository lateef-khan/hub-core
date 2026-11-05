# License: MIT

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from hub_erp.service import rule
from hub_erp.service.types.component_end import ComponentEnd
from hub_erp.service.types.term import Term


def row(
	name, start, parts_end=None, labor_end=None, customer=None, parts_lifetime=False, labor_lifetime=False
):
	"""A coverage whose Components rows are Parts and Labor ending on these days, or covered for life."""
	ends = (("Parts", parts_end, parts_lifetime), ("Labor", labor_end, labor_lifetime))
	return SimpleNamespace(
		name=name,
		start_date=start,
		customer=customer,
		components=[
			ComponentEnd(component=component, end_date=end, lifetime=lifetime)
			for component, end, lifetime in ends
			if end or lifetime
		],
	)


# A unit sold on 2026-01-01 with a one-year warranty, and a plan sold with it that covers it for two years in all.
STANDARD = row("WC-1", date(2026, 1, 1), date(2027, 1, 1), date(2026, 4, 1), "Acme")
PLAN = row("WC-2", date(2026, 1, 1), date(2028, 1, 1), None, "Acme")


@pytest.mark.parametrize(
	("item", "expected"),
	[
		({"warranty_period": "365"}, 365),
		({"warranty_period": 90}, 90),
		({"warranty_period": "1 year"}, None),
		({"warranty_period": None}, None),
		({"warranty_period": "0"}, None),
		({"is_warranty_plan": 1, "warranty_period": "30"}, None),
	],
)
def test_an_item_gives_its_warranty_period_in_days_to_the_whole_unit_and_a_plan_gives_none(item, expected):
	assert rule.whole_unit_days(item) == expected


def test_days_are_counted_from_the_start_date():
	assert rule.end_date(date(2026, 1, 31), 30) == date(2026, 3, 2)
	assert rule.end_date(date(2026, 1, 31), None) is None


def named(answer, component):
	return next(part for part in answer.components if part.component == component)


def test_the_unit_is_covered_until_the_latest_end_date_not_the_sum():
	answer = rule.answer([STANDARD, PLAN], date(2027, 6, 1))
	parts = named(answer, "Parts")
	assert (parts.covered_until, parts.covered) == (date(2028, 1, 1), True)
	assert answer.coverages == ("WC-2",)


def test_each_component_ends_on_its_own_date():
	answer = rule.answer([STANDARD], date(2026, 6, 1))
	assert (named(answer, "Parts").covered, named(answer, "Labor").covered) == (True, False)
	assert named(answer, "Labor").covered_until == date(2026, 4, 1)


def test_the_components_of_an_answer_keep_the_order_the_coverage_lists_them():
	answer = rule.answer([STANDARD], date(2026, 6, 1))
	assert [part.component for part in answer.components] == ["Parts", "Labor"]


def test_the_last_day_is_covered_and_the_next_is_not():
	assert named(rule.answer([STANDARD], date(2027, 1, 1)), "Parts").covered
	assert not named(rule.answer([STANDARD], date(2027, 1, 2)), "Parts").covered


def test_a_coverage_that_has_not_started_does_not_count():
	later = row("WC-3", date(2026, 7, 1), date(2027, 7, 1), date(2027, 7, 1))
	answer = rule.answer([later], date(2026, 6, 1))
	assert (answer.coverages, answer.components) == ((), ())


def test_a_unit_with_no_coverage_is_not_covered():
	answer = rule.answer([], date(2026, 6, 1))
	assert (answer.any_covered, answer.coverages, answer.components) == (False, (), ())


def test_the_serial_no_copy_is_the_latest_end_date_and_the_newest_customer():
	resold = row("WC-4", date(2026, 9, 1), date(2027, 9, 1), date(2027, 9, 1), "Beta")
	stamp = rule.stamp([STANDARD, resold])
	assert stamp.warranty_expiry_date == date(2027, 9, 1)
	assert stamp.customer == "Beta"


def test_a_coverage_with_no_customer_leaves_the_customer_alone():
	stamp = rule.stamp([row("WC-5", date(2026, 1, 1), date(2027, 1, 1))])
	assert stamp.customer is None


def test_a_lifetime_component_is_copied_as_start_plus_365000_days():
	lifetime_parts = row("WC-7", date(2026, 1, 1), labor_end=date(2027, 1, 1), parts_lifetime=True)
	assert rule.stamp([lifetime_parts]).warranty_expiry_date == date(2026, 1, 1) + timedelta(days=365000)
	lifetime_labor = row("WC-8", date(2026, 3, 15), parts_end=date(2027, 3, 15), labor_lifetime=True)
	assert rule.stamp([lifetime_labor]).warranty_expiry_date == date(2026, 3, 15) + timedelta(days=365000)


@pytest.mark.parametrize("component", ["Frame", "Motor"])
def test_a_lifetime_component_beyond_parts_and_labor_gives_the_far_date_too(component):
	other = row("WC-9", date(2026, 1, 1), parts_end=date(2027, 1, 1))
	other.components.append(ComponentEnd(component=component, end_date=None, lifetime=True))
	assert rule.stamp([other]).warranty_expiry_date == date(2026, 1, 1) + timedelta(days=365000)


def test_the_copy_is_the_latest_end_of_any_component_when_none_is_for_life():
	other = row("WC-10", date(2026, 1, 1), parts_end=date(2027, 1, 1))
	other.components.append(ComponentEnd(component="Motor", end_date=date(2031, 1, 1)))
	assert rule.stamp([other]).warranty_expiry_date == date(2031, 1, 1)


def test_the_copy_of_no_coverage_has_no_date():
	assert rule.stamp([]).warranty_expiry_date is None


@pytest.mark.parametrize(
	("item", "expected"),
	[
		({"has_serial_no": 1}, True),
		({"warranty_period": "365"}, True),
		({"warranty_period": "1 year"}, False),
		({"warranty_period": "0"}, False),
		({}, False),
		({"has_serial_no": 1, "disabled": 1}, False),
		({"has_serial_no": 1, "has_variants": 1}, False),
		({"has_serial_no": 1, "is_warranty_plan": 1}, False),
		({"is_warranty_plan": 1, "warranty_period": "730"}, False),
		({"warranty_period": "365", "disabled": 1}, False),
		({"has_warranty_terms": 1}, True),
		({"has_warranty_terms": 1, "disabled": 1}, False),
	],
)
def test_an_item_that_gives_a_warranty_or_has_serials_is_registrable_unless_off_or_a_template_or_a_plan(
	item, expected
):
	assert rule.is_registrable(item) is expected


def term(component, days=None, use=None, lifetime=0):
	return {"component": component, "use": use, "days": days, "lifetime": lifetime}


# A treadmill's terms, as the design's example of one model with home and business terms: the motor is for life at home
# and 5 years in a business; the frame is 10 years for any use.
TREADMILL_TERMS = [
	term("Labor", 730, "Residential"),
	term("Parts", 1095, "Residential"),
	term("Motor", lifetime=1, use="Residential"),
	term("Labor", 365, "Commercial"),
	term("Parts", 1095, "Commercial"),
	term("Motor", 1825, "Commercial"),
	term("Frame", 3650),
]


def test_the_uses_of_an_item_are_the_ones_its_terms_name_in_their_order():
	assert rule.uses_of(TREADMILL_TERMS) == ["Residential", "Commercial"]
	assert rule.uses_of([term("Parts", 365)]) == []


def test_the_terms_of_a_use_are_its_own_rows_and_the_rows_for_any_use():
	assert rule.terms_of({}, TREADMILL_TERMS, "Commercial") == [
		Term(component="Labor", days=365),
		Term(component="Parts", days=1095),
		Term(component="Motor", days=1825),
		Term(component="Frame", days=3650),
	]


def test_with_no_use_given_the_terms_are_the_first_use_the_table_names():
	assert rule.terms_of({}, TREADMILL_TERMS, None) == [
		Term(component="Labor", days=730),
		Term(component="Parts", days=1095),
		Term(component="Motor", days=None, lifetime=True),
		Term(component="Frame", days=3650),
	]


def test_a_use_row_with_no_days_takes_the_component_out_of_that_use():
	rows = [term("Frame", 3650), term("Frame", 0, "Commercial")]
	assert rule.terms_of({}, rows, "Commercial") == []
	assert rule.terms_of({}, rows, "Residential") == [Term(component="Frame", days=3650)]


def test_an_item_with_no_terms_gives_its_warranty_period_to_the_whole_unit():
	assert rule.terms_of({"warranty_period": "365"}, [], None) == [Term(component=None, days=365)]
	assert rule.terms_of({"warranty_period": "0"}, [], None) == []


def test_a_plan_item_with_no_terms_gives_no_coverage():
	assert rule.terms_of({"is_warranty_plan": 1, "warranty_period": "365"}, [], None) == []


def test_a_whole_unit_term_ends_its_days_after_the_start_with_no_component():
	ends = rule.ends_of(date(2026, 1, 1), rule.terms_of({"warranty_period": "365"}, [], None))
	assert ends == [ComponentEnd(component=None, end_date=date(2027, 1, 1))]


def test_each_term_ends_its_days_after_the_start_and_a_lifetime_term_has_no_end():
	ends = rule.ends_of(
		date(2026, 5, 1),
		[Term(component="Parts", days=1095), Term(component="Motor", days=None, lifetime=True)],
	)
	assert ends == [
		ComponentEnd(component="Parts", end_date=date(2029, 4, 30)),
		ComponentEnd(component="Motor", end_date=None, lifetime=True),
	]


def covered(name, start, *components):
	return SimpleNamespace(name=name, start_date=start, customer=None, components=list(components))


# The design's banner: bought on 1 May 2026, today 1 June 2026 with labor over, the frame and the motor for life and the
# deck for 8 years.
BOUGHT = covered(
	"WC-7",
	date(2026, 5, 1),
	ComponentEnd(component="Parts", end_date=date(2029, 5, 1)),
	ComponentEnd(component="Labor", end_date=date(2026, 5, 1)),
	ComponentEnd(component="Frame", end_date=None, lifetime=True),
	ComponentEnd(component="Motor", end_date=None, lifetime=True),
	ComponentEnd(component="Deck", end_date=date(2034, 5, 1)),
)


def test_the_answer_names_each_component_the_coverage_lists():
	answer = rule.answer([BOUGHT], date(2026, 6, 1))
	assert [
		(part.component, part.covered_until, part.covered, part.lifetime) for part in answer.components
	] == [
		("Parts", date(2029, 5, 1), True, False),
		("Labor", date(2026, 5, 1), False, False),
		("Frame", None, True, True),
		("Motor", None, True, True),
		("Deck", date(2034, 5, 1), True, False),
	]


def test_a_coverage_covers_while_one_component_does():
	answer = rule.answer([BOUGHT], date(2031, 1, 1))
	assert [part.component for part in answer.components if part.covered] == ["Frame", "Motor", "Deck"]
	assert answer.coverages == ("WC-7",)
	assert answer.any_covered


def test_two_coverages_take_the_latest_end_of_each_component_never_the_sum():
	plan = covered(
		"WC-8",
		date(2026, 5, 1),
		ComponentEnd(component="Deck", end_date=date(2036, 5, 1)),
		ComponentEnd(component="Motor", end_date=date(2027, 5, 1)),
	)
	answer = rule.answer([BOUGHT, plan], date(2035, 1, 1))
	deck, motor = named(answer, "Deck"), named(answer, "Motor")
	assert (deck.covered_until, deck.covered) == (date(2036, 5, 1), True)
	assert (motor.lifetime, motor.covered) == (True, True)


def test_a_lifetime_component_covers_with_no_end_date():
	forever = covered("WC-9", date(2026, 5, 1), ComponentEnd(component="Parts", end_date=None, lifetime=True))
	parts = named(rule.answer([forever], date(2050, 1, 1)), "Parts")
	assert (parts.covered, parts.lifetime, parts.covered_until) == (True, True, None)


# A coverage of the whole unit (a row with no component) covers every component; a named one covers only itself.
def test_a_whole_unit_coverage_covers_any_component_while_it_lasts():
	whole = covered("WC-10", date(2026, 1, 1), ComponentEnd(component=None, end_date=date(2027, 1, 1)))
	assert rule.covers(rule.answer([whole], date(2026, 6, 1)), "Frame")
	assert rule.covers(rule.answer([whole], date(2026, 6, 1)), None)
	assert not rule.covers(rule.answer([whole], date(2027, 1, 2)), "Frame")


def test_a_named_component_covers_only_itself():
	answer = rule.answer([STANDARD], date(2026, 2, 1))
	assert rule.covers(answer, "Parts")
	assert not rule.covers(answer, "Frame")
	assert not rule.covers(answer, None)


def test_a_component_that_has_ended_does_not_cover_it():
	assert not rule.covers(rule.answer([STANDARD], date(2026, 6, 1)), "Labor")


# Uses as a company might set them up: one for its business buyers, one for its home buyers, one for neither.
USE_TYPES = {"Commercial": "Company", "Residential": "Individual"}


def test_a_coverage_with_no_use_takes_the_use_for_the_buyers_customer_type():
	uses = ["Residential", "Commercial", "Rental"]
	assert rule.use_for(uses, USE_TYPES, "Company") == "Commercial"
	assert rule.use_for(uses, USE_TYPES, "Individual") == "Residential"


def test_a_coverage_for_a_dealer_takes_the_first_use_whatever_its_customer_type_is():
	uses = ["Residential", "Commercial", "Rental"]
	assert rule.use_for(uses, USE_TYPES, "Company", for_dealer=True) == "Residential"
	assert (
		rule.use_for(["Commercial", "Residential"], USE_TYPES, "Individual", for_dealer=True) == "Commercial"
	)
	assert rule.use_for([], USE_TYPES, "Company", for_dealer=True) is None


def test_with_no_use_for_the_buyers_customer_type_the_coverage_takes_the_first_use():
	uses = ["Rental", "Commercial"]
	assert rule.use_for(uses, USE_TYPES, "Partnership") == "Rental"
	assert rule.use_for(uses, USE_TYPES, None) == "Rental"
	assert rule.use_for(uses, {}, "Company") == "Rental"
	assert rule.use_for([], USE_TYPES, "Company") is None


def test_a_coverage_with_a_lifetime_component_never_expires():
	frame = ComponentEnd(component="Frame", end_date=None, lifetime=True)
	assert rule.status_of(date(2040, 1, 1), [frame]) == rule.ACTIVE


def test_a_coverage_is_active_until_its_last_component_ends():
	deck = ComponentEnd(component="Deck", end_date=date(2034, 5, 1))
	parts = ComponentEnd(component="Parts", end_date=date(2029, 5, 1))
	assert rule.status_of(date(2034, 5, 1), [parts, deck]) == rule.ACTIVE
	assert rule.status_of(date(2034, 5, 2), [parts, deck]) == rule.EXPIRED


# The design's coverage view: one short status, then a row per component with the covered ones first.
def test_the_view_of_the_banner_is_partly_covered_with_the_covered_components_first():
	view = rule.view_of(rule.answer([BOUGHT], date(2026, 6, 1)))
	assert (view.status, view.covered, view.total) == (rule.PARTLY, 4, 5)
	assert [(row.component, row.covered_until, row.covered, row.lifetime) for row in view.rows] == [
		("Parts", date(2029, 5, 1), True, False),
		("Frame", None, True, True),
		("Motor", None, True, True),
		("Deck", date(2034, 5, 1), True, False),
		("Labor", date(2026, 5, 1), False, False),
	]


# Days left count the last covered day as a day: a part covered until today has 1 day left, so a covered part never shows 0.
def test_days_left_count_from_the_day_asked_to_the_end_day_included():
	def days(on_date):
		return {part.component: part.days_left for part in rule.answer([BOUGHT], on_date).components}

	assert days(date(2026, 6, 1)) == {
		"Parts": 1066,
		"Labor": None,
		"Frame": None,
		"Motor": None,
		"Deck": 2892,
	}
	assert days(date(2029, 5, 1))["Parts"] == 1
	assert days(date(2029, 5, 2))["Parts"] is None


def test_the_view_is_covered_when_every_component_is_and_not_covered_when_none_is():
	assert rule.view_of(rule.answer([STANDARD], date(2026, 2, 1))).status == rule.COVERED
	assert rule.view_of(rule.answer([STANDARD], date(2027, 2, 1))).status == rule.NOT_COVERED
	nothing = rule.view_of(rule.answer([], date(2026, 6, 1)))
	assert (nothing.status, nothing.covered, nothing.total, nothing.rows) == (rule.NOT_COVERED, 0, 0, ())
