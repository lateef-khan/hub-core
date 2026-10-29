# License: MIT
"""The dealer setup a site starts with: the Customer Group "Dealers", named in Support Settings.

It is made once, the first time the setting has never been saved, and only when ERPNext's setup has made the root
Customer Group. A setting the company cleared stays clear. It is a group of groups, so a company can sort its dealers
into child groups, such as one for each sales channel.
"""

import frappe

from hub_erp.service.dealers import settings

GROUP_NAME = "Dealers"


def seed_dealer_group() -> list[str]:
	"""Makes the group and names it in Support Settings. Returns the settings it wrote."""
	if _saved(settings.GROUP):
		return []
	group = _group()
	if not group:
		return []
	frappe.db.set_single_value(settings.SUPPORT_SETTINGS, settings.GROUP, group)
	return [settings.GROUP]


def _saved(field: str) -> bool:
	# `tabSingles` has no `creation` column, so the read must not use the default order.
	return bool(
		frappe.db.get_value(
			"Singles", {"doctype": settings.SUPPORT_SETTINGS, "field": field}, "field", order_by=None
		)
	)


def _group() -> str | None:
	if frappe.db.exists(settings.CUSTOMER_GROUP, GROUP_NAME):
		return GROUP_NAME
	root = frappe.get_all(
		settings.CUSTOMER_GROUP, filters={"is_group": 1}, order_by="lft asc", limit=1, pluck="name"
	)
	if not root:
		return None
	frappe.get_doc(
		{
			"doctype": settings.CUSTOMER_GROUP,
			"customer_group_name": GROUP_NAME,
			"parent_customer_group": root[0],
			"is_group": 1,
		}
	).insert(ignore_permissions=True)
	return GROUP_NAME
