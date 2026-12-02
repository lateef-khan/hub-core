# License: MIT
"""A contractor's labor pricing, and what a visit costs by it.

The company picks the pricing of each contractor (Supplier `labor_pricing`). The amounts are not fields of their own:
they are the prices of two service Items, the visit fee and the labor hour (Support Settings), on the contractor's buying
Price List (Supplier `default_price_list`). The purchase invoice of the visit then uses the same prices.

No framework here but the translation, so the rules can be tested without a site.
"""

from dataclasses import dataclass
from datetime import date

from frappe import _

PER_HOUR = "Per hour"
FLAT_PER_VISIT = "Flat per visit"
FEE_AND_HOURS = "Visit fee + per hour"
LABOR_PRICINGS = (PER_HOUR, FLAT_PER_VISIT, FEE_AND_HOURS)

# The two kinds of line a visit's Purchase Order has: the visit fee Item, and the labor hour Item.
FEE_LINE = "fee"
HOUR_LINE = "hour"


@dataclass(frozen=True)
class Line:
	kind: str
	qty: float
	rate: float


def needs_fee(pricing: str) -> bool:
	return pricing in (FLAT_PER_VISIT, FEE_AND_HOURS)


def needs_rate(pricing: str) -> bool:
	return pricing in (PER_HOUR, FEE_AND_HOURS)


def estimate(pricing: str, visit_fee: float | None, hourly_rate: float | None, hours: float) -> float | None:
	"""The cost of one visit of `hours`. None when the pricing is not set, or an amount it needs has no price."""
	if pricing not in LABOR_PRICINGS:
		return None
	if (needs_fee(pricing) and visit_fee is None) or (needs_rate(pricing) and hourly_rate is None):
		return None
	total = (visit_fee if needs_fee(pricing) else 0) + (hourly_rate * hours if needs_rate(pricing) else 0)
	return round(total, 2)


def order_lines(
	pricing: str, visit_fee: float | None, hourly_rate: float | None, hours: float
) -> list[Line] | None:
	"""The lines of the Purchase Order of one visit: the visit fee once, and the hourly rate for `hours`, as the pricing says.
	None when `estimate` has none, or when an hourly pricing has no hours to pay."""
	if estimate(pricing, visit_fee, hourly_rate, hours) is None or (needs_rate(pricing) and hours <= 0):
		return None
	lines = []
	if needs_fee(pricing):
		lines.append(Line(FEE_LINE, 1, visit_fee))
	if needs_rate(pricing):
		lines.append(Line(HOUR_LINE, hours, hourly_rate))
	return lines


def above_cap(estimate: float | None, cap: float) -> bool:
	"""Whether `estimate` is over a rule's `max_estimate`; a cap of 0 is no limit, and no estimate is never over."""
	return cap > 0 and estimate is not None and estimate > cap


def pricing_text(pricing: str, fee: str, rate: str) -> str:
	"""What the contractor charges, in words: `fee` and `rate` are the formatted amounts, blank when there is no price."""
	if pricing not in LABOR_PRICINGS:
		return ""
	if (needs_fee(pricing) and not fee) or (needs_rate(pricing) and not rate):
		return _("{0}: no price on the contractor's Price List").format(_(pricing))
	if pricing == PER_HOUR:
		return _("{0} per hour").format(rate)
	if pricing == FLAT_PER_VISIT:
		return _("{0} per visit").format(fee)
	return _("Visit fee {0} + {1} per hour").format(fee, rate)


def estimate_basis(pricing: str, fee: str, rate: str, hours: float) -> str:
	"""How the estimate adds up, for the picked contractor: "Visit fee $49.00 + 1.5 h × $95.00"."""
	if pricing == PER_HOUR:
		return _("{0} h × {1}").format(_hours(hours), rate)
	if pricing == FLAT_PER_VISIT:
		return _("Flat {0}").format(fee)
	if pricing == FEE_AND_HOURS:
		return _("Visit fee {0} + {1} h × {2}").format(fee, _hours(hours), rate)
	return ""


def _hours(hours: float) -> str:
	return f"{hours:g}"


def choose_price(prices: list[dict], price_list: str, item_code: str, supplier: str, on: date) -> dict | None:
	"""The Item Price of `item_code` on `price_list` that holds `on`: one made for this supplier wins over one for every
	supplier, then the one valid from the latest day. The ERP reads a buying price the same way."""
	found = [
		price
		for price in prices
		if price["price_list"] == price_list
		and price["item_code"] == item_code
		and (price.get("supplier") or "") in ("", supplier)
		and (not price.get("valid_from") or price["valid_from"] <= on)
		and (not price.get("valid_upto") or price["valid_upto"] >= on)
	]
	if not found:
		return None
	return max(found, key=lambda price: (bool(price.get("supplier")), price.get("valid_from") or date.min))
