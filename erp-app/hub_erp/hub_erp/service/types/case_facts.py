# License: MIT

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Visit:
	"""A live visit (Task) of the claim."""

	name: str
	done: bool


@dataclass(frozen=True)
class CaseFacts:
	"""What the Case path bar knows about one Warranty Claim and the records that follow it.

	`issue` is the case the claim serves, if any. `items` is how many `Add` part rows the claim has and `to_order` how many of
	those are on no live Quotation or Sales Order. `quotation` is the live Quotation that holds items no Sales Order holds yet and `quotation_submitted` says it is submitted. `order` is the claim's newest live Sales Order and `order_submitted` says it is submitted.
	`shipment` is the newest document that shipped a part row (`doctype`, `name`) and `shipped` says every item has gone out.
	`tries` holds the names of the claims of that Issue that are not Cancelled and that the caller may read, oldest first.
	`tries` holds the names of the claims of that Issue that are not Cancelled and that the caller may read, oldest first.
	`closed` says the claim is Closed or Cancelled, so no step is next. `hidden` holds the keys of the steps whose records the
	caller may not read."""

	claim: str
	closed: bool = False
	issue: str | None = None
	items: int = 0
	to_order: int = 0
	quotation: str | None = None
	quotation_submitted: bool = False
	order: str | None = None
	order_submitted: bool = False
	shipment: tuple[str, str] | None = None
	shipped: bool = False
	visits: tuple[Visit, ...] = ()
	tries: tuple[str, ...] = ()
	hidden: frozenset[str] = field(default_factory=frozenset)
