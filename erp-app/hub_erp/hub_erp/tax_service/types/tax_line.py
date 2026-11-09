# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class TaxLine:
	"""One line of a sale that the tax service prices: an item row, or the shipping charge."""

	# Unique on the document; the answer names its lines by it.
	number: str
	item_code: str
	description: str
	quantity: float
	# The line's net amount, before tax, in the document's currency. A return has a negative one.
	amount: float
	# The code of the line's Tax Group for the chosen service. None: the service's own default.
	tax_code: str | None = None
