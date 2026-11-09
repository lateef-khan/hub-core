# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class TaxAnswer:
	"""What a tax service answers: the tax of the whole document, in the document's currency."""

	total_tax: float
