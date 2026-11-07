# License: MIT
"""What ERPNext knows about a line when it looks up a price or a Pricing Rule: the order's own fields, then the line's.

It is built as ERPNext builds it in `AccountsController.set_missing_item_details`, so `matching.py` and `list_price.py`
ask ERPNext's own functions the same question ERPNext asks.
"""

import frappe

SELLING = "selling"


def line_context(doc, row) -> frappe._dict:
	"""The arguments of ERPNext's Pricing Rule matching and Item Price lookup for `row` of `doc`."""
	context = frappe._dict({fieldname: doc.get(fieldname) for fieldname in doc.meta.get_valid_columns()})

	# A Quotation's customer is its party, as ERPNext reads it.
	if doc.doctype == "Quotation" and doc.get("quotation_to") == "Customer" and doc.get("party_name"):
		context.customer = doc.party_name

	context.update(row.as_dict())
	context.update(
		{
			"doctype": doc.doctype,
			"name": doc.name,
			"child_doctype": row.doctype,
			"child_docname": row.name,
			"price_list": doc.get("selling_price_list"),
			"transaction_type": SELLING,
		}
	)

	if not context.get("transaction_date"):
		context.transaction_date = doc.get("posting_date")

	return context
