# License: MIT
"""Reads the usage settings from the purchasing section of Buying Settings."""

import frappe

from hub_erp.purchasing.settings import BUYING_SETTINGS, DEFAULT_COVER_MONTHS, DEFAULT_USAGE_MONTHS
from hub_erp.usage.types.usage_settings import UsageSettings
from hub_erp.usage.types.warehouse_range import WarehouseRange


def read_usage_settings() -> UsageSettings:
	settings = frappe.get_single(BUYING_SETTINGS)
	return UsageSettings(
		usage_months=settings.usage_months or DEFAULT_USAGE_MONTHS,
		cover_months=settings.cover_months or DEFAULT_COVER_MONTHS,
		add_lead_time_demand=bool(settings.add_lead_time_demand),
		stock_entry_types=tuple(row.stock_entry_type for row in settings.usage_stock_entry_types or []),
		stock_warehouse=_warehouse_range(settings.stock_warehouse or _top_warehouse()),
	)


def _top_warehouse() -> str | None:
	"""The default company's top warehouse: the group that has no parent warehouse ("All Warehouses")."""
	company = frappe.db.get_single_value("Global Defaults", "default_company")
	if not company:
		return None
	return frappe.db.get_value(
		"Warehouse",
		{"company": company, "is_group": 1, "parent_warehouse": ["is", "not set"]},
		"name",
		order_by="lft",
	)


def _warehouse_range(name: str | None) -> WarehouseRange | None:
	if not name:
		return None
	place = frappe.db.get_value("Warehouse", name, ["lft", "rgt"])
	return WarehouseRange(lft=place[0], rgt=place[1]) if place else None
