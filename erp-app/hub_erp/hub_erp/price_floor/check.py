# License: MIT
"""The price floor check: a Sales Order or Quotation line may not be priced below the floor a Pricing Rule gives it.

A Pricing Rule with a Floor Price List (`custom_fields.py`) says: an item it matches may not be sold for less than
the item's price on that list. ERPNext's own matching finds the rules of a line (`matching.py`), ERPNext's own
Item Price lookup gives the floor (`list_price.py`), and the line's net rate is compared with it (`rule.py`). The
net rate is the price the customer pays for a unit after the line discount and the order's discount, so a price typed
into Rate, a discount and a discount on the whole order are all held to the floor.

`validate` runs on every save and on submit, and checks every line. "Update Items" on a submitted Sales Order runs
`before_update_after_submit` instead, which checks the lines it adds or reprices (`check_changed_lines`).

A rule with "Block below floor" stops the save with every line named, in one message. A rule without it warns. These are
left alone: a return, a line that is free under the warranty (`given_under_warranty`, which the warranty gate owns), a
free item of a Pricing Rule, a line with no item, an item with no price on the floor list, and the user with the role of
Selling Settings' Price Floor Override Role.

A web shop cart and the order the shop makes from it (`order_type` Shopping Cart) are held to the floor too, but the
shopper's message names only the item: never the floor price, its list or the rule.

A Sales Invoice and a Delivery Note are not checked: they copy the rate of the order, which a person with the override
role may have set below the floor, and the person who bills or ships may not have that role.
"""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from hub_erp.price_floor import list_price, matching, rule, settings
from hub_erp.price_floor.types.floor import Floor


def check_floor(doc, method=None) -> None:
	"""The `validate` hook of Sales Order and Quotation: every line."""
	_check(doc, lambda row: True)


def check_changed_lines(doc, method=None) -> None:
	"""The `before_update_after_submit` hook of Sales Order, which "Update Items" on a submitted order runs instead of
	`validate`: the lines that are new or whose net rate changed. A line left as it was is not held to a floor again, so
	a person without the override role can still change the delivery date of an order that a manager priced lower."""
	before = doc.get_doc_before_save()
	old = {row.name: flt(row.net_rate) for row in (before.get("items") if before else [])}

	_check(doc, lambda row: row.name not in old or flt(row.net_rate) != old[row.name])


def _check(doc, is_checked) -> None:
	if doc.get("is_return") or _may_override() or not matching.has_floor_rules():
		return

	blocked, warned = [], []
	for row in doc.get("items") or []:
		if not row.get("item_code") or row.get("given_under_warranty") or row.get("is_free_item"):
			continue
		if not is_checked(row):
			continue

		precision = row.precision("net_rate")
		hit = rule.breach(flt(row.get("net_rate"), precision), _floors(doc, row, precision))
		if hit:
			(blocked if hit.block else warned).append(_describe(doc, row, hit))

	title = _("Price below the floor")
	if warned:
		frappe.msgprint("<br>".join(warned), title=title, indicator="orange")
	if blocked:
		frappe.throw("<br>".join(blocked), title=title)


def _may_override() -> bool:
	role = settings.override_role()
	return bool(role) and role in frappe.get_roles()


def _floors(doc, row, precision: int) -> list[Floor]:
	"""The floor of each rule that matches the line and whose list has a price for the item."""
	floors = []
	for pricing_rule in matching.floor_rules(doc, row):
		price = list_price.rate_on_list(pricing_rule["floor_price_list"], doc, row)
		if price:
			floors.append(
				Floor(
					rule=pricing_rule["name"],
					price_list=pricing_rule["floor_price_list"],
					price=flt(price, precision),
					block=bool(pricing_rule.get("block_below_floor")),
				)
			)

	return floors


def _describe(doc, row, floor: Floor) -> str:
	if doc.get("order_type") == "Shopping Cart":
		return _("{0} cannot be sold at this price. Please contact us.").format(row.item_code)

	return _(
		"Row {0}: {1} is priced at {2}. The lowest price allowed is {3}, the price on {4} (Pricing Rule {5})."
	).format(
		row.idx,
		row.item_code,
		fmt_money(row.net_rate, currency=doc.currency),
		fmt_money(floor.price, currency=doc.currency),
		floor.price_list,
		floor.rule,
	)
