# License: MIT

from types import SimpleNamespace

from hub_erp.service import billing_rule as rule
from hub_erp.service.billing_rule import PricedPart


def part(name, action, item_code="BELT", qty=1):
	return SimpleNamespace(name=name, action=action, item_code=item_code, qty=qty)


ROWS = [
	part("P1", "Add"),
	part("P2", "Remove"),
	part("P3", "Add", "CONSOLE"),
	part("P4", "Remove", "MOTOR"),
]


def test_only_add_rows_that_no_live_document_holds_go_on_an_order():
	assert [row.name for row in rule.to_order(ROWS, held={})] == ["P1", "P3"]
	assert [row.name for row in rule.to_order(ROWS, held={"P1": ("Sales Order", "SO-1")})] == ["P3"]
	assert rule.to_order(ROWS, held={"P1", "P3"}) == []


def test_only_remove_rows_that_are_not_in_stock_yet_are_received():
	assert [row.name for row in rule.to_receive(ROWS, received=set())] == ["P2", "P4"]
	assert [row.name for row in rule.to_receive(ROWS, received={"P2"})] == ["P4"]


def test_time_rows_add_up_to_the_hours_and_the_amount_of_one_labor_line():
	# 2 h at 95.00 and 1.5 h at 95.00: 3.5 h, 332.50, one line at 95.00 an hour.
	labor = rule.labor_of(
		[
			SimpleNamespace(billing_hours=2.0, billing_amount=190.0),
			SimpleNamespace(billing_hours=1.5, billing_amount=142.5),
		]
	)
	assert (labor.hours, labor.amount, labor.rate) == (3.5, 332.5, 95.0)


def test_no_time_is_no_labor_and_no_rate():
	labor = rule.labor_of([])
	assert (labor.hours, labor.amount, labor.rate) == (0, 0, 0.0)


def test_the_customer_pays_the_uncovered_parts_and_the_labor_and_the_warranty_pays_the_covered_parts():
	# The console board is covered: it bills 0 and costs 249.00. The belt is not: it bills 60.00 and costs 20.00.
	parts = [
		PricedPart(covered=True, amount=0.0, cost=249.0),
		PricedPart(covered=False, amount=60.0, cost=20.0),
	]
	totals = rule.totals(parts, rule.labor_of([SimpleNamespace(billing_hours=2.0, billing_amount=190.0)]))
	assert (totals.parts_amount, totals.labor_amount, totals.warranty_cost) == (60.0, 190.0, 249.0)
	assert totals.customer_pays == 250.0


def test_a_claim_with_nothing_costs_and_bills_nothing():
	totals = rule.totals([], rule.labor_of([]))
	assert (totals.customer_pays, totals.warranty_cost) == (0, 0)
