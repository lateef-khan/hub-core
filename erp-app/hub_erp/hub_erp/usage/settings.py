# License: MIT
"""Reads the usage settings from the purchasing section of Buying Settings."""

import frappe

from hub_erp.purchasing.settings import (
	BUYING_SETTINGS,
	DEFAULT_COVER_DAYS,
	DEFAULT_REORDER_MODE,
	DEFAULT_SAFETY_DAYS,
	DEFAULT_USAGE_DAYS,
	REORDER_MODE_USAGE,
)
from hub_erp.usage.types.stock_warehouse import StockWarehouse
from hub_erp.usage.types.usage_settings import UsageSettings


def read_usage_settings() -> UsageSettings:
	settings = frappe.get_single(BUYING_SETTINGS)
	return UsageSettings(
		usage_days=settings.usage_days or DEFAULT_USAGE_DAYS,
		cover_days=settings.cover_days or DEFAULT_COVER_DAYS,
		safety_days=settings.safety_days or DEFAULT_SAFETY_DAYS,
		add_lead_time_demand=bool(settings.add_lead_time_demand),
		stock_entry_types=tuple(row.stock_entry_type for row in settings.usage_stock_entry_types or []),
		stock_warehouse=_stock_warehouse(settings.stock_warehouse),
		reorder_from_usage=(settings.reorder_mode or DEFAULT_REORDER_MODE) == REORDER_MODE_USAGE,
	)


def _stock_warehouse(name: str | None) -> StockWarehouse | None:
	if not name:
		return None
	place = frappe.db.get_value("Warehouse", name, ["company", "lft", "rgt"])
	return StockWarehouse(name=name, company=place[0], lft=place[1], rgt=place[2]) if place else None
