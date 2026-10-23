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


def test_only_remove_rows_in_stock_and_not_on_their_way_out_are_sent_out():
	assert [row.name for row in rule.to_send_out(ROWS, in_stock={"P1", "P2", "P4"}, sent_out=set())] == [
		"P2",
		"P4",
	]
	assert [row.name for row in rule.to_send_out(ROWS, in_stock={"P2", "P4"}, sent_out={"P4"})] == ["P2"]
	assert rule.to_send_out(ROWS, in_stock=set(), sent_out=set()) == []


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


def shipped(name, action="Add", item_code="BELT", delivery_name=None):
	return SimpleNamespace(name=name, action=action, item_code=item_code, delivery_name=delivery_name)


def test_parts_are_done_when_every_add_part_is_shipped():
	rows = [shipped("P1", delivery_name="DN-1"), shipped("P2", "Remove"), shipped("P3", delivery_name="DN-2")]
	assert rule.parts_done(rows, invoiced=set(), stock_items={"BELT"})


def test_parts_are_not_done_while_one_add_part_is_not_shipped():
	rows = [shipped("P1", delivery_name="DN-1"), shipped("P3")]
	assert not rule.parts_done(rows, invoiced={"P3"}, stock_items={"BELT"})


def test_a_part_that_is_not_a_stock_item_is_done_once_invoiced():
	rows = [shipped("P1", delivery_name="DN-1"), shipped("P2", item_code="CLEANING KIT")]
	assert rule.parts_done(rows, invoiced={"P2"}, stock_items={"BELT"})
	assert not rule.parts_done(rows, invoiced=set(), stock_items={"BELT"})


def test_a_claim_with_no_add_part_is_not_a_parts_claim():
	assert not rule.parts_done([shipped("P2", "Remove")], invoiced=set(), stock_items=set())
	assert not rule.parts_done([], invoiced=set(), stock_items=set())


def test_an_order_line_is_shipped_when_all_of_it_is_delivered():
	assert rule.is_shipped(2, 2)
	assert not rule.is_shipped(2, 1)
	assert not rule.is_shipped(0, 0)
