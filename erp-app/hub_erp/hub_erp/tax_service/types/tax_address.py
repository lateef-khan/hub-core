# License: MIT

from dataclasses import dataclass


@dataclass(frozen=True)
class TaxAddress:
	"""A place the tax service prices a sale for: the ship-from or the ship-to of a document."""

	line1: str = ""
	line2: str = ""
	city: str = ""
	# The two-letter code of a US state, as the tax services take it (ERPNext's Address may hold the name).
	region: str = ""
	postal_code: str = ""
	# ISO 3166-1 alpha-2, upper case ("US").
	country: str = ""
