# License: MIT

import pytest

from hub_erp.supplier_pi import rule


def check(rate, list_rate=100.0, qty=10.0, po_qty=10.0, has_po=True, tolerance=5.0):
	return rule.check_line(rate, list_rate, qty, po_qty, has_po, tolerance)


def test_a_rate_equal_to_the_list_rate_is_a_match_at_zero_percent():
	line = check(100.0)
	assert (line.result, line.change_pct, line.list_rate) == (rule.MATCH, 0, 100.0)


def test_105_against_a_list_rate_of_100_is_exactly_5_percent_and_inside_a_5_percent_tolerance():
	"""1.05 against 1.00 is 5.000000000000004 percent in floating point; the rule rounds it to 5."""
	line = check(1.05, list_rate=1.0)
	assert (line.result, line.change_pct) == (rule.PRICE_WITHIN_TOLERANCE, 5)


def test_a_rate_more_than_the_tolerance_above_the_list_rate_is_over_tolerance():
	line = check(106.0)
	assert (line.result, line.change_pct) == (rule.PRICE_OVER_TOLERANCE, 6)


def test_the_tolerance_counts_below_the_list_rate_too():
	assert check(95.0).result == rule.PRICE_WITHIN_TOLERANCE
	low = check(94.0)
	assert (low.result, low.change_pct) == (rule.PRICE_OVER_TOLERANCE, -6)


def test_a_line_with_no_list_rate_has_no_percent_and_needs_a_person():
	line = check(80.0, list_rate=None)
	assert (line.result, line.change_pct, line.list_rate) == (rule.PRICE_OVER_TOLERANCE, None, None)


def test_a_zero_tolerance_accepts_only_the_list_rate():
	assert check(100.0, tolerance=0).result == rule.MATCH
	assert check(100.5, tolerance=0).result == rule.PRICE_OVER_TOLERANCE


def test_a_quantity_other_than_the_po_quantity_differs():
	assert check(100.0, qty=12.0, po_qty=10.0).result == rule.QTY_DIFFERS
	assert check(100.0, qty=8.0, po_qty=10.0).result == rule.QTY_DIFFERS


def test_an_item_the_po_lacks_is_not_on_po():
	assert check(100.0, po_qty=None).result == rule.NOT_ON_PO


def test_a_pi_with_no_po_is_checked_on_price_alone():
	assert check(100.0, po_qty=None, has_po=False).result == rule.MATCH
	assert check(110.0, qty=99.0, po_qty=None, has_po=False).result == rule.PRICE_OVER_TOLERANCE


def test_the_po_comes_before_the_price():
	"""A line off the PO is not on the PO, however wrong its price; a different quantity beats a price over tolerance."""
	assert check(500.0, po_qty=None).result == rule.NOT_ON_PO
	assert check(500.0, qty=12.0).result == rule.QTY_DIFFERS
	assert check(500.0).result == rule.PRICE_OVER_TOLERANCE


@pytest.mark.parametrize(
	("result", "decision", "kept"),
	[
		(rule.PRICE_OVER_TOLERANCE, rule.ACCEPT, rule.ACCEPT),
		(rule.PRICE_OVER_TOLERANCE, rule.ASK_SUPPLIER, rule.ASK_SUPPLIER),
		(rule.QTY_DIFFERS, rule.ACCEPT, rule.ACCEPT),
		(rule.NOT_ON_PO, rule.ADD_TO_PO, rule.ADD_TO_PO),
		(rule.MISSING_ON_PI, rule.REMOVE_FROM_PO, rule.REMOVE_FROM_PO),
		(rule.MISSING_ON_PI, rule.ASK_SUPPLIER, rule.ASK_SUPPLIER),
		(rule.NOT_ON_PO, rule.REMOVE_FROM_PO, ""),
		(rule.MISSING_ON_PI, rule.ADD_TO_PO, ""),
		(rule.MATCH, rule.ASK_SUPPLIER, ""),
		(rule.PRICE_WITHIN_TOLERANCE, rule.ACCEPT, ""),
		(rule.QTY_DIFFERS, None, ""),
	],
)
def test_a_decision_is_kept_only_while_it_fits_the_result(result, decision, kept):
	assert rule.kept_decision(result, decision) == kept
