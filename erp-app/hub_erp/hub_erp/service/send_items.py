# License: MIT
"""Send items: the item picker of a case and of a Warranty Claim.

The picker is the Item Explorer in a dialog (`public/js/item_explorer.bundle.js`, `pick`). These calls give it what only
the service side knows:

- `picker_filters` opens it on the default BOM of the serial's model, so the list holds that model's items.
- `quote` says, for the picked lines, which are covered (as the claim that takes them says) and what the customer pays,
  priced the way the Sales Order will price them (`billing.priced_parts`), and what the warranty costs.
- `send` makes the Warranty Claim and the Sales Order in one step: the Issue's open claim takes the lines (a new claim
  is made when it has none), and the order is made from the claim's lines that no live order holds
  (`billing.make_sales_order`). Nothing is submitted: a person reviews the order and submits it.

A line is covered when the claim's Parts Covered is: it comes from the serial's coverage, as `claims.fill_coverage`
works it out for any claim.
"""

import frappe
from frappe import _

from hub_erp.service import billing, claims, coverage
from hub_erp.service import billing_rule as rule

ISSUE = "Issue"
WARRANTY_CLAIM = "Warranty Claim"
SALES_ORDER = "Sales Order"
SERIAL_NO = "Serial No"
BOM = "BOM"
CLAIM_DONE = ("Closed", "Cancelled")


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
	parts_covered: int | str | None = None,
) -> dict:
	"""What the picked `items` (`[{item_code, qty}]`) cost, for a unit and a customer. A line is covered as the claim
	that takes it is: `parts_covered` when the claim form gives it, else the Parts Covered of the `issue`'s open claim,
	else what the serial's coverage says today. Returns `lines` (each `item_code`, `covered`, `amount` the customer pays
	and `cost` the warranty pays), `warranty_cost`, `customer_pays` and `currency`."""
	frappe.has_permission(WARRANTY_CLAIM, "read", throw=True)
	lines = _lines(items)
	claim = _draft_claim(serial_no, customer, _parts_covered(serial_no, issue, parts_covered))
	for line in lines:
		claim.append("parts", {**line, "action": rule.ADD, "covered": claim.parts_covered})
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
	for line in lines:
		claim.append("parts", {**line, "action": rule.ADD, "covered": claim.parts_covered})
	claim.save()
	order = billing.make_sales_order(claim.name)
	order.insert()
	return {"claim": claim.name, "sales_order": order.name}


def _open_claim_name(issue: str) -> str | None:
	names = frappe.get_all(
		WARRANTY_CLAIM,
		filters={"issue": issue, "status": ("not in", CLAIM_DONE)},
		order_by="creation desc",
		limit=1,
		pluck="name",
	)
	return names[0] if names else None


def _open_claim(issue: str):
	name = _open_claim_name(issue)
	if not name:
		return None
	claim = frappe.get_doc(WARRANTY_CLAIM, name)
	claim.check_permission("write")
	return claim


def _parts_covered(serial_no: str | None, issue: str | None, parts_covered: int | str | None) -> int:
	if parts_covered is not None:
		return int(parts_covered)
	open_claim = _open_claim_name(issue) if issue else None
	if open_claim:
		frappe.has_permission(WARRANTY_CLAIM, "read", doc=open_claim, throw=True)
		return int(frappe.db.get_value(WARRANTY_CLAIM, open_claim, "parts_covered") or 0)
	return int(coverage.resolve(serial_no).parts_covered) if serial_no else 0


def _draft_claim(serial_no: str | None, customer: str | None, parts_covered: int):
	"""A claim that is never saved: the rows to price, with the Parts Covered the real claim gives them."""
	claim = frappe.new_doc(WARRANTY_CLAIM)
	claim.update(
		{
			"serial_no": serial_no,
			"customer": customer,
			"company": frappe.defaults.get_user_default("Company")
			or frappe.defaults.get_global_default("company"),
			"parts_covered": parts_covered,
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
