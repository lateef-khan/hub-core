# License: MIT
"""What a delivery to a dealer writes on a unit and what its cancel or return clears, and the check of the day a unit was bought against the day it shipped."""

from datetime import date


def fields_to_fill(current: dict, dealer: str, shipped_on: date | None) -> dict:
	"""The Serial No fields a delivery to `dealer` fills: `dealer` and `shipped_on`, each only when the unit has none, so
	an earlier shipment (or a company's own load of shipments) is never overwritten. `shipped_on` None: the document
	is an invoice that moved no stock, so it says nothing about the ship day."""
	fill = {}
	if not current.get("dealer"):
		fill["dealer"] = dealer
	if shipped_on and not current.get("shipped_on"):
		fill["shipped_on"] = shipped_on
	return fill


def fields_to_clear(current: dict, dealer: str) -> dict:
	"""The Serial No fields a cancelled or returned delivery to `dealer` clears: `dealer` and `shipped_on`, only when the
	unit still names that dealer, so a later shipment to another dealer is kept."""
	if current.get("dealer") != dealer:
		return {}
	return {"dealer": None, "shipped_on": None}


def bought_before_shipped(bought_on: date, shipped_on: date | None) -> bool:
	"""Whether a unit was bought before it left the company, which a date typed by a caller can say. The same day is
	not before. A unit with no ship day is never before it."""
	return bool(shipped_on) and bought_on < shipped_on
