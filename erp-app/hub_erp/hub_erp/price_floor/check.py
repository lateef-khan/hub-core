# License: MIT
"""The price floor check: a Sales Order or Quotation line may not be priced below the floor of the order's price list.

A Price List with a Floor Price List (`custom_fields.py`) says: an order on it may not sell an item for less than the
item's price on that list (`floor_list.py`). ERPNext's own Item Price lookup gives the floor (`list_price.py`), and the
line's net rate is compared with it. The net rate is the price the customer pays for a unit after the line discount and
the order's discount, so a price typed into Rate, a discount and a discount on the whole order are all held to the
floor. The order's price list follows the customer (the Customer's, then its group's Default Price List), so a retail
buyer and a dealer are each held to the floor their own list names. No Pricing Rule is read.

`validate` runs on every save and on submit, and checks every line. "Update Items" on a submitted Sales Order runs
`before_update_after_submit` instead, which checks the lines it adds or reprices (`check_changed_lines`).

A line below the floor stops the save, with every such line named in one message. These are left alone: a return, a
line that is free under the warranty (`given_under_warranty`, which the warranty gate owns), a free item of a Pricing
Rule, a line with no item, an item with no price on the floor list, an order on a price list with no floor or with a
disabled floor list, and the user with the role of Selling Settings' Price Floor Override Role.

A web shop cart and the order the shop makes from it (`order_type` Shopping Cart) are held to the floor too, but the
shopper's message names only the item: never the floor price or its list.

A Sales Invoice and a Delivery Note are not checked: they copy the rate of the order, which a person with the override
role may have set below the floor, and the person who bills or ships may not have that role.
"""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from hub_erp.price_floor import floor_list, list_price, settings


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
	if doc.get("is_return") or _may_override():
		return

	price_list = floor_list.of(doc)
	if not price_list:
		return

	below = []
	for row in doc.get("items") or []:
		if not row.get("item_code") or row.get("given_under_warranty") or row.get("is_free_item"):
			continue
		if not is_checked(row):
			continue

		precision = row.precision("net_rate")
		price = flt(list_price.rate_on_list(price_list, doc, row), precision)
		if price and flt(row.get("net_rate"), precision) < price:
			below.append(_describe(doc, row, price_list, price))

	if below:
		frappe.throw("<br>".join(below), title=_("Price below the floor"))


def _may_override() -> bool:
	role = settings.override_role()
	return bool(role) and role in frappe.get_roles()


def _describe(doc, row, price_list: str, price: float) -> str:
	if doc.get("order_type") == "Shopping Cart":
		return _("{0} cannot be sold at this price. Please contact us.").format(row.item_code)

	return _("Row {0}: {1} is priced at {2}. The lowest price allowed is {3}, the price on {4}.").format(
		row.idx,
		row.item_code,
		fmt_money(row.net_rate, currency=doc.currency),
		fmt_money(price, currency=doc.currency),
		price_list,
	)
