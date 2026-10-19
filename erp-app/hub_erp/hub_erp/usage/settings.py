# License: MIT
"""Reads the usage settings from the purchasing section of Buying Settings."""

import frappe

from hub_erp.purchasing.settings import BUYING_SETTINGS, DEFAULT_COVER_MONTHS, DEFAULT_USAGE_MONTHS
from hub_erp.usage.types.stock_warehouse import StockWarehouse
from hub_erp.usage.types.usage_settings import UsageSettings


def read_usage_settings() -> UsageSettings:
	settings = frappe.get_single(BUYING_SETTINGS)
	return UsageSettings(
		usage_months=settings.usage_months or DEFAULT_USAGE_MONTHS,
		cover_months=settings.cover_months or DEFAULT_COVER_MONTHS,
		add_lead_time_demand=bool(settings.add_lead_time_demand),
		stock_entry_types=tuple(row.stock_entry_type for row in settings.usage_stock_entry_types or []),
		stock_warehouse=_stock_warehouse(settings.stock_warehouse or _top_warehouse()),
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


def _stock_warehouse(name: str | None) -> StockWarehouse | None:
	if not name:
		return None
	place = frappe.db.get_value("Warehouse", name, ["company", "lft", "rgt"])
	return StockWarehouse(name=name, company=place[0], lft=place[1], rgt=place[2]) if place else None
