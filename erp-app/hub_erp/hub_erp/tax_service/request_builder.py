# License: MIT
"""Turns an ERPNext document (Quotation, Sales Order, Sales Invoice) into the `TaxRequest` a provider is asked.

The ship-to is the document's shipping address, else its billing address. The ship-from is the document's company
address, else the company's default one. The shipping charge is the tax row ERPNext's Shipping Rule adds, sent as a
line of its own so it gets the shipping Tax Group's code.
"""

from collections.abc import Callable

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_company_address

from hub_erp.state_list import lookup
from hub_erp.state_list.states import resolve
from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_line import TaxLine
from hub_erp.tax_service.types.tax_request import TaxRequest
from hub_erp.tax_service.types.tax_service_error import TaxServiceError

SHIPPING_NUMBER = "shipping"
SHIPPING_ITEM = "Shipping"


def build_request(doc, tax_code_of: Callable[[str], str | None], shipping_code: str | None) -> TaxRequest:
	"""The request for `doc`. `tax_code_of(item_code)` gives an item's tax code. Raises `TaxServiceError` when the
	document has no address to price a sale for."""
	lines = [
		TaxLine(
			number=str(row.idx if row.get("idx") else position),
			item_code=row.item_code,
			description=row.get("item_name") or row.item_code,
			quantity=abs(row.qty),
			amount=row.get("net_amount") if row.get("net_amount") is not None else row.get("amount"),
			tax_code=tax_code_of(row.item_code),
		)
		for position, row in enumerate(doc.get("items"), start=1)
	]
	shipping = shipping_charge(doc)
	if shipping:
		lines.append(TaxLine(SHIPPING_NUMBER, SHIPPING_ITEM, SHIPPING_ITEM, 1, shipping, shipping_code))
	original_code = doc.get("return_against") if doc.get("is_return") else None
	return TaxRequest(
		document_code=doc.name,
		customer_code=doc.get("customer") or doc.get("party_name") or "",
		date=str(doc.get("posting_date") or doc.get("transaction_date") or ""),
		currency=doc.get("currency") or "",
		ship_from=ship_from(doc),
		ship_to=ship_to(doc),
		lines=tuple(lines),
		is_return=bool(doc.get("is_return")),
		original_code=original_code or "",
		original_date=str(frappe.db.get_value("Sales Invoice", original_code, "posting_date") or "")
		if original_code
		else "",
	)


def shipping_charge(doc) -> float:
	"""What the document's Shipping Rule charges: its tax rows on the rule's account."""
	if not doc.get("shipping_rule"):
		return 0.0
	account = frappe.db.get_value("Shipping Rule", doc.get("shipping_rule"), "account")
	return sum(row.tax_amount or 0 for row in doc.get("taxes") if row.account_head == account)


def ship_to(doc) -> TaxAddress:
	name = doc.get("shipping_address_name") or doc.get("customer_address")
	if not name:
		raise TaxServiceError(_("Add a shipping address so the tax can be worked out."))
	place = read_address(name)
	if not place.country or not (place.postal_code or (place.city and place.region)):
		raise TaxServiceError(
			_("The shipping address needs a country and a ZIP code, or a city and a state.")
		)
	return place


def ship_from(doc) -> TaxAddress:
	name = doc.get("company_address") or get_company_address(doc.get("company")).company_address
	if not name:
		raise TaxServiceError(_("Add an address to the company so the tax can be worked out."))
	return read_address(name)


def read_address(name: str) -> TaxAddress:
	row = frappe.db.get_value(
		"Address",
		name,
		["address_line1", "address_line2", "city", "state", "pincode", "country"],
		as_dict=True,
	)
	row = row or {}
	country = lookup.country_code(row.get("country"))

	return TaxAddress(
		line1=row.get("address_line1") or "",
		line2=row.get("address_line2") or "",
		city=row.get("city") or "",
		region=region_code(row.get("state") or "", country),
		postal_code=row.get("pincode") or "",
		country=country,
	)


def region_code(state: str, country: str) -> str:
	"""The state or province as its ISO 3166-2 code without the country (`TX`, `ON`), read from the state list. A state
	the country's list does not know goes on as typed."""
	typed = state.strip()
	if not country:
		return typed

	return resolve(typed, country, lookup.rows_for(country)) or typed
