# License: MIT
"""What the tax service hooks read off a document."""

import frappe


def rows_on(doc, account: str) -> list:
	"""The document's tax rows on `account`. ERPNext's Tax Rule and tax template put the row there, or leave it out."""
	return [row for row in doc.get("taxes") if account and row.account_head == account]


def taxed_rows(doc, settings) -> list:
	"""The rows the service prices: the document's rows on its company's Tax Account. None when the service is off
	for that company. Every hook asks this one question."""
	return rows_on(doc, settings.tax_account) if settings.enabled else []


def is_exempt(doc) -> bool:
	"""The document, or its Customer, is ticked "exempt from sales tax" (ERPNext's own field). No call is made for it."""
	if doc.get("exempt_from_sales_tax"):
		return True
	customer = doc.get("customer") or (
		doc.get("party_name") if doc.get("quotation_to") == "Customer" else None
	)
	return bool(customer and frappe.db.get_value("Customer", customer, "exempt_from_sales_tax"))
