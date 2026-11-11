# License: MIT
"""Send items: the item picker of a case and of a Warranty Claim.

The picker is the Item Explorer in a dialog (`public/js/item_explorer.bundle.js`, `pick`). These calls give it what only
the service side knows:

- `picker_filters` opens it on the default BOM of the serial's model, so the list holds that model's items.
- `quote` says, for the picked lines, which are covered and what the customer pays, priced the way the Sales Order will
  price them (`billing.priced_parts`), and what the warranty costs.
- `send` makes the Warranty Claim and the Sales Order in one step: the Issue's open claim takes the lines (a new claim
  is made when it has none), and the order is made from the claim's lines that no live order holds
  (`billing.make_sales_order`). Nothing is submitted: a person reviews the order and submits it.

A line is covered when the serial's coverage covers its Item: by the Item's own Warranty Component, else by Support Settings'
Component for unlisted parts (`warranty_gate.covered_items`), on the claim's Issue Date.
"""

import frappe
from frappe import _

from hub_erp.service import billing, claims, warranty_gate
from hub_erp.service import billing_rule as rule

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SALES_ORDER = "Sales Order"
SERIAL_NO = "Serial No"
BOM = "BOM"


@frappe.whitelist()
def picker_filters(serial_no: str | None = None) -> dict:
	"""The filters the picker opens with: the default BOM of the serial's model, blank when the serial has none (the
	picker then lists every Item)."""
	frappe.has_permission(BOM, "read", throw=True)
	item_code = frappe.db.get_value(SERIAL_NO, serial_no, "item_code") if serial_no else None
	bom = (
		frappe.db.get_value(BOM, {"item": item_code, "is_default": 1, "is_active": 1, "docstatus": 1}, "name")
		if item_code
		else None
	)
	return {"bom": bom or ""}


@frappe.whitelist()
def quote(
	items: str | list,
	serial_no: str | None = None,
	customer: str | None = None,
	issue: str | None = None,
	on_date: str | None = None,
) -> dict:
	"""What the picked `items` (`[{item_code, qty}]`) cost, for a unit and a customer. A line is covered when the
	serial's coverage covers its Item on the day of the claim that takes it: `on_date` when the claim form gives it, else
	the Issue Date of the `issue`'s open claim, else today. Returns `lines` (each `item_code`, `covered`, `amount` the
	customer pays and `cost` the warranty pays), `warranty_cost`, `customer_pays` and `currency`."""
	frappe.has_permission(WARRANTY_CLAIM, "read", throw=True)
	lines = _lines(items)
	claim = _draft_claim(serial_no, customer)
	_append(claim, lines, _quote_day(issue, on_date))
	priced = billing.priced_parts(claim)
	totals = rule.totals(priced, rule.labor_of([]))
	return {
		"lines": [
			{
				"item_code": line["item_code"],
				"covered": part.covered,
				"amount": part.amount,
				"cost": part.cost,
			}
			for line, part in zip(lines, priced, strict=True)
		],
		"warranty_cost": totals.warranty_cost,
		"customer_pays": totals.customer_pays,
		"currency": frappe.get_cached_value("Company", claim.company, "default_currency"),
	}


@frappe.whitelist()
def send(issue: str, items: str | list) -> dict:
	"""Makes the Warranty Claim of the Issue (or uses its open one) with the picked `items`, and a draft Sales Order for
	the claim's lines that no live order holds. Returns the `claim` and the `sales_order`."""
	frappe.has_permission(WARRANTY_CLAIM, "create", throw=True)
	frappe.has_permission(SALES_ORDER, "create", throw=True)
	lines = _lines(items)
	case = frappe.get_doc(ISSUE, issue)
	case.check_permission("read")
	if case.status == "Closed":
		frappe.throw(_("{0} is Closed.").format(issue))
	if not case.customer:
		frappe.throw(_("Name the customer on {0} first.").format(issue))
	claim = _open_claim(issue) or claims.make_warranty_claim(issue)
	_append(claim, lines, claim.complaint_date)
	claim.save()
	order = billing.make_sales_order(claim.name)
	order.insert()
	return {"claim": claim.name, "sales_order": order.name}


def _open_claim(issue: str):
	name = claims.open_claim_of(issue)
	if not name:
		return None
	claim = frappe.get_doc(WARRANTY_CLAIM, name)
	claim.check_permission("write")
	return claim


def _append(claim, lines: list[dict], on_date) -> None:
	"""Adds the lines to the claim, each Covered as the serial's coverage on `on_date` covers its Item."""
	covered = warranty_gate.covered_items(claim.serial_no, [line["item_code"] for line in lines], on_date)
	for line in lines:
		claim.append("parts", {**line, "action": rule.ADD, "covered": covered[line["item_code"]]})


def _quote_day(issue: str | None, on_date: str | None) -> str | None:
	"""The day a quote asks the coverage about: `on_date`, else the Issue Date of the Issue's open claim, else today
	(None)."""
	if on_date:
		return on_date
	open_claim = claims.open_claim_of(issue) if issue else None
	if not open_claim:
		return None
	frappe.has_permission(WARRANTY_CLAIM, "read", doc=open_claim, throw=True)
	return frappe.db.get_value(WARRANTY_CLAIM, open_claim, "complaint_date")


def _draft_claim(serial_no: str | None, customer: str | None):
	"""A claim that is never saved: the rows to price."""
	claim = frappe.new_doc(WARRANTY_CLAIM)
	claim.update(
		{
			"serial_no": serial_no,
			"customer": customer,
			"company": frappe.defaults.get_user_default("Company")  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start
			or frappe.defaults.get_global_default("company"),  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start
		}
	)
	return claim


def _lines(items: str | list) -> list[dict]:
	"""The picked lines as `{item_code, qty}`, each with a quantity above 0."""
	lines = [{"item_code": line["item_code"], "qty": line["qty"]} for line in frappe.parse_json(items) or []]
	if not lines:
		frappe.throw(_("Pick at least one item first."))
	for line in lines:
		if not line["qty"] or float(line["qty"]) <= 0:
			frappe.throw(_("Qty of {0} must be more than 0.").format(line["item_code"]))
	return lines
