# License: MIT
"""The rules of parts and billing on a Warranty Claim: which part rows go on an order, into stock or out of it, what the
billable time comes to, and what the claim costs and bills.

Plain functions with no framework in them, so the code that builds the documents (`billing.py`) and the tests use the
same rule. A part row is any object with `name`, `action`, `item_code` and `qty`; a priced part is any object with
`covered`, `amount` and `cost`; a time row is any object with `billing_hours` and `billing_amount`.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass

from hub_erp.service.types.billing_totals import BillingTotals, Labor

ADD = "Add"
REMOVE = "Remove"


def to_order(rows: Iterable, held: Collection[str]) -> list:
	"""The Add rows that are not on a live Quotation or Sales Order yet, in their order. `held` holds the names of the
	rows that are."""
	return [row for row in rows if row.action == ADD and row.name not in held]


def to_receive(rows: Iterable, received: Collection[str]) -> list:
	"""The Remove rows whose faulty part has not been put into stock yet. `received` holds the names of the rows
	whose Stock Entry is live."""
	return [row for row in rows if row.action == REMOVE and row.name not in received]


def to_send_out(rows: Iterable, in_stock: Collection[str], sent_out: Collection[str]) -> list:
	"""The Remove rows whose faulty part is in stock and is not on its way out yet. `in_stock` holds the names of the
	rows whose Stock Entry is submitted; `sent_out` the names of the rows whose scrap or supplier return is live."""
	return [row for row in rows if row.action == REMOVE and row.name in in_stock and row.name not in sent_out]


def is_shipped(ordered: float, delivered: float) -> bool:
	"""An order line is shipped when all of it is delivered. A line with nothing ordered is not."""
	return ordered > 0 and delivered >= ordered


def parts_done(rows: Iterable, invoiced: Collection[str], stock_items: Collection[str]) -> bool:
	"""Whether a claim's parts are all done: it has an `Add` row, and each one is shipped (`delivery_name`), or, when its
	Item is not a stock Item and so never ships, invoiced. `invoiced` holds the names of the rows on a submitted Sales
	Invoice; `stock_items` the Item codes kept in stock. `Remove` rows do not count: the faulty part is the company's."""
	adds = [row for row in rows if row.action == ADD]
	return bool(adds) and all(
		row.delivery_name or (row.item_code not in stock_items and row.name in invoiced) for row in adds
	)


def labor_of(rows: Iterable) -> Labor:
	"""The hours and the amount of the billable time rows."""
	rows = list(rows)
	return Labor(
		hours=sum(row.billing_hours or 0 for row in rows),
		amount=sum(row.billing_amount or 0 for row in rows),
	)


def totals(parts: Iterable, labor: Labor) -> BillingTotals:
	"""What the claim bills and what it costs.

	A covered part bills nothing; its `cost` is what the warranty pays. The customer pays the amount of the parts that
	are not covered and the labor."""
	parts = list(parts)
	return BillingTotals(
		parts_amount=sum(part.amount for part in parts if not part.covered),
		labor_amount=labor.amount,
		warranty_cost=sum(part.cost for part in parts if part.covered),
	)


@dataclass(frozen=True)
class PricedPart:
	"""A part row with what it bills (`amount`, at the order's rate) and what it costs (`cost`, at stock cost)."""

	covered: bool
	amount: float
	cost: float
