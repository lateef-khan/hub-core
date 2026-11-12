# License: MIT
"""What the Shipping % of a band changes in ERPNext's Shipping Rule class (`hooks.py` `extend_doctype_class`).

ERPNext's Shipping Rule gives each band of a "Net Total" or "Net Weight" rule one fixed Shipping Amount. A band with a
Shipping % above 0 here charges that percent of the net total instead, for a price list such as "over 100 is 15% of the
parts total". Only the amount lookup changes: ERPNext still picks the band, adds the row to the taxes table with the
rule's account and cost center, and converts it to the order's currency, so the Hub Core tax service still sees the
row as freight (`tax_service/request_builder.py`).

A band has a fixed Shipping Amount or a Shipping %, not both, and a percent works only in a rule that is calculated
on Net Total, the value the percent is taken of. Leave the Shipping Amount at 0 in a percent band.
"""

from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _
from frappe.utils import flt

NET_TOTAL = "Net Total"


class PercentShippingRule:
	def validate(self):
		super().validate()
		self.validate_shipping_percents()

	def validate_shipping_percents(self):
		for band in self.get("conditions"):
			percent = band.get("shipping_percent") or 0

			if percent < 0:
				frappe.throw(_("Shipping % cannot be negative in row {0}").format(band.idx))

			if percent and band.get("shipping_amount"):
				frappe.throw(
					_("Row {0} has a Shipping Amount and a Shipping %. Use one of them.").format(band.idx)
				)

			if percent and self.calculate_based_on != NET_TOTAL:
				frappe.throw(
					_("Shipping % works only when Calculate Based On is Net Total (row {0}).").format(
						band.idx
					)
				)

	def get_shipping_amount_from_rules(self, value):
		# A cart emptied of its last item has no net total yet (None). ERPNext reads that as 0, so do the same.
		value = flt(value)

		band = matching_band(self.get("conditions"), value)

		if band and (band.get("shipping_percent") or 0) > 0:
			return percent_of(value, band.shipping_percent)

		return super().get_shipping_amount_from_rules(value)


def matching_band(bands, value):
	"""The band ERPNext's own lookup picks for `value`: the first with no To Value, or one that holds it."""
	for band in bands:
		if not band.to_value or flt(band.from_value) <= value <= flt(band.to_value):
			return band

	return None


def percent_of(value: float, percent: float) -> float:
	"""`percent` of `value`, to cents, a half cent up."""
	cents = Decimal(str(value)) * Decimal(str(percent)) / 100

	return float(cents.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
