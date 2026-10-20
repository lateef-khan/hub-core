# License: MIT

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class PiLine:
	"""One line of a supplier's PI (a Supplier Quotation Item), with what the PI check wrote on it."""

	name: str
	item_code: str
	uom: str
	# What the supplier says: the quantity and the unit price.
	qty: float
	rate: float
	# What the check found: the quantity on the PO, the price on the price list, and what it made of them.
	po_qty: float
	list_rate: float
	result: str
	# What the person chose for a line that needs one.
	decision: str


@dataclass(frozen=True)
class PriceRow:
	"""A buying Item Price row of one supplier, for one item and unit of measure, on one price list."""

	name: str
	rate: float
	valid_from: date | None
	valid_upto: date | None


@dataclass(frozen=True)
class PriceChange:
	"""A new dated price: `valid_upto` is its own last day, `close` the rows it takes over from, each with the
	last day it keeps."""

	rate: float
	valid_from: date
	valid_upto: date | None
	close: tuple[tuple[str, date], ...]
