# License: MIT
"""The Supplier Quotation hooks of the supplier's PI (`hooks.py` `doc_events`).

- `before_validate` fills each line's Item from the supplier part number (`item_codes.py`), and lets the ERP
  save the Missing on PI lines, which have quantity 0 (the ERP refuses a zero quantity otherwise).
- `validate` runs after the ERP's own validate, which has set each line's unit, conversion factor and
  quantity in stock units, and checks the PI (`check.py`). A quotation with no `purchase_order` is not a PI
  and is not checked.
- `check_again` is the "Check again" button: it saves the quotation, which checks it.
"""

import frappe
from frappe.utils import flt

from hub_erp.supplier_pi.check import check_against_po, clear_check, is_placeholder
from hub_erp.supplier_pi.item_codes import fill_item_codes

SUPPLIER_QUOTATION = "Supplier Quotation"


def before_validate(doc, method=None) -> None:
	fill_item_codes(doc)
	if not any(is_placeholder(row) for row in doc.items):
		return
	# The ERP's before_validate has set the flag from Buying Settings; its zero check in validate skips the
	# whole quotation once the flag is on, so the check stays here for the PI's own lines.
	if not doc.flags.allow_zero_qty:
		for row in doc.items:
			if not is_placeholder(row) and not flt(row.qty):
				frappe.throw(
					frappe._("Row #{0}: Quantity for Item {1} cannot be zero.").format(
						row.idx, frappe.bold(row.item_code)
					),
					title=frappe._("Invalid Quantity"),
				)
	doc.flags.allow_zero_qty = True


def validate(doc, method=None) -> None:
	if doc.get("purchase_order"):
		check_against_po(doc)
	else:
		clear_check(doc)


@frappe.whitelist(methods=["POST"])
def check_again(supplier_quotation: str) -> None:
	"""Checks a draft PI again. The user must be able to write the quotation."""
	doc = frappe.get_doc(SUPPLIER_QUOTATION, supplier_quotation)
	if doc.docstatus != 0:
		frappe.throw(frappe._("Only a draft Supplier Quotation can be checked again."))
	doc.save()
