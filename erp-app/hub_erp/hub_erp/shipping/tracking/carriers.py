# License: MIT
"""The carriers Hub Core knows by name, and how the carrier of a tracking number is chosen (docs/erp-app/tracking/index.md,
"Which carrier"): the text the caller gives (a carrier or a Transporter), else the Transporter of the Delivery Note that
holds the number, else the shape of the number. None when nothing names one: the answer then has no link."""

import re

import frappe

from hub_erp.shared.company_hooks import hook_settings
from hub_erp.shipping.shipped import CARRIER_HOOK
from hub_erp.shipping.tracking.types.carrier import Carrier

DELIVERY_NOTE = "Delivery Note"
SUPPLIER = "Supplier"

CARRIERS = (
	Carrier(
		key="ups",
		name="UPS",
		names=("ups", "united parcel service"),
		link_format="https://www.ups.com/track?tracknum={number}",
		patterns=(re.compile(r"1Z[0-9A-Z]{16}"),),
	),
	Carrier(
		key="usps",
		name="USPS",
		names=("usps", "united states postal service", "us postal service"),
		link_format="https://tools.usps.com/go/TrackConfirmAction?tLabels={number}",
		# A domestic barcode (22 digits), the same with its ZIP code before it (420 and 5 or 9 digits), and an
		# international item (two letters, nine digits, US).
		patterns=(re.compile(r"(420\d{5}(\d{4})?)?9[1-5]\d{20}"), re.compile(r"[A-Z]{2}\d{9}US")),
	),
	Carrier(
		key="fedex",
		name="FedEx",
		names=("fedex", "federal express"),
		link_format="https://www.fedex.com/fedextrack/?trknbr={number}",
		patterns=(re.compile(r"\d{12}"), re.compile(r"\d{15}")),
	),
	Carrier(
		key="dhl",
		name="DHL",
		names=("dhl",),
		link_format="https://www.dhl.com/global-en/home/tracking/tracking-express.html?submit=1&tracking-id={number}",
		patterns=(re.compile(r"\d{10}"),),
	),
)

_BY_KEY = {carrier.key: carrier for carrier in CARRIERS}


def by_key(key: str | None) -> Carrier | None:
	return _BY_KEY.get(key or "")


def choose(number: str, text: str | None = None) -> Carrier | None:
	"""The carrier of `number`: the one `text` names, else the one its Delivery Note's Transporter names, else a guess
	from the number's shape."""
	return of_text(text) or of_note(number) or guess(number)


def named(text: str | None) -> Carrier | None:
	"""The carrier whose key or name is a whole word of `text`, in any case: "FedEx Ground" is FedEx."""
	folded = (text or "").casefold()
	if not folded:
		return None

	for carrier in CARRIERS:
		if any(re.search(rf"\b{re.escape(name)}\b", folded) for name in (carrier.key, *carrier.names)):
			return carrier

	return None


def of_text(text: str | None) -> Carrier | None:
	"""The carrier a carrier text or a Transporter (a Supplier) names: the text itself, else the company's carrier text
	of that Transporter (`hub_erp_carrier_transporters`), else the Transporter's Supplier Name."""
	if not text:
		return None

	found = named(text)
	if found:
		return found

	texts = [carrier for carrier, supplier in hook_settings(CARRIER_HOOK).items() if supplier == text]
	texts.append(frappe.db.get_value(SUPPLIER, {"name": text, "is_transporter": 1}, "supplier_name"))
	return next(filter(None, map(named, texts)), None)


def of_note(number: str) -> Carrier | None:
	"""The carrier of the Transporter on the newest Delivery Note (not cancelled) whose tracking number is `number`."""
	notes = frappe.get_all(
		DELIVERY_NOTE,
		filters={"lr_no": number, "docstatus": ["<", 2]},
		fields=["transporter", "transporter_name"],
		order_by="creation desc",
		limit=1,
	)
	if not notes:
		return None

	return of_text(notes[0].transporter) or named(notes[0].transporter_name)


def guess(number: str) -> Carrier | None:
	"""The first carrier one of whose number shapes is the whole number."""
	return next(
		(carrier for carrier in CARRIERS if any(pattern.fullmatch(number) for pattern in carrier.patterns)),
		None,
	)
