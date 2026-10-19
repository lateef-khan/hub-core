# License: MIT
"""What left the stock warehouse: one grouped query over the Stock Ledger.

Odoo 19's `monthly_demand` counts the stock that leaves the warehouse (to customers, to production, to
other warehouses). It does not count a move between two places inside the warehouse, scrap, or returns.
This is the same count on ERPNext's Stock Ledger Entry. Every row counted:

- is not cancelled, and has `actual_qty` below 0 (it left);
- sits in a warehouse inside the stock warehouse (`lft` and `rgt` of the Warehouse tree);
- was posted in the window, today included;
- is a Delivery Note, a Sales Invoice (which updates stock) or a POS Invoice row; or a Stock Entry row of
  one of the Stock Entry Types the settings name. A row of a Stock Entry that moves the stock to a
  warehouse inside the stock warehouse is a shelf move and never counts.

A Stock Reconciliation, a Purchase Receipt or Invoice (a purchase return) never counts. A customer's
return has `actual_qty` above 0, so nothing is taken off the total for it.
"""

from datetime import date

import frappe

from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings

SALES_VOUCHER_TYPES = ("Delivery Note", "Sales Invoice", "POS Invoice")
STOCK_ENTRY = "Stock Entry"

# `%(name)s` parameters only, so one statement serves MariaDB and the tests' stand-in database.
QUERY = """
SELECT
	sle.item_code AS item_code,
	SUM(-sle.actual_qty) AS quantity,
	MIN(sle.posting_date) AS first_date
FROM `tabStock Ledger Entry` sle
INNER JOIN `tabWarehouse` warehouse ON warehouse.name = sle.warehouse
LEFT JOIN `tabStock Entry` entry
	ON sle.voucher_type = 'Stock Entry' AND entry.name = sle.voucher_no
LEFT JOIN `tabStock Entry Detail` entry_row
	ON sle.voucher_type = 'Stock Entry' AND entry_row.name = sle.voucher_detail_no
WHERE sle.is_cancelled = 0
	AND sle.actual_qty < 0
	AND sle.posting_date >= %(start)s
	AND sle.posting_date <= %(end)s
	AND warehouse.lft >= %(lft)s
	AND warehouse.rgt <= %(rgt)s
	AND (
		sle.voucher_type IN ('Delivery Note', 'Sales Invoice', 'POS Invoice')
		{stock_entry_rule}
	)
GROUP BY sle.item_code
"""

STOCK_ENTRY_RULE = """
		OR (
			sle.voucher_type = 'Stock Entry'
			AND entry.stock_entry_type IN ({types})
			AND (
				COALESCE(entry_row.t_warehouse, '') = ''
				OR NOT EXISTS (
					SELECT 1 FROM `tabWarehouse` target
					WHERE target.name = entry_row.t_warehouse
						AND target.lft >= %(lft)s
						AND target.rgt <= %(rgt)s
				)
			)
		)
"""


def outflows_in_window(settings: UsageSettings, start: date, end: date) -> dict[str, Outflow]:
	"""The outflow of every item that had one between `start` and `end`, both days included."""
	if settings.stock_warehouse is None:
		return {}
	values = {
		"start": start,
		"end": end,
		"lft": settings.stock_warehouse.lft,
		"rgt": settings.stock_warehouse.rgt,
	}
	stock_entry_rule = ""
	if settings.stock_entry_types:
		names = {f"type_{index}": name for index, name in enumerate(settings.stock_entry_types)}
		values.update(names)
		stock_entry_rule = STOCK_ENTRY_RULE.format(types=", ".join(f"%({name})s" for name in names))
	rows = frappe.db.sql(QUERY.format(stock_entry_rule=stock_entry_rule), values, as_dict=True)
	return {row["item_code"]: Outflow(float(row["quantity"]), _as_date(row["first_date"])) for row in rows}


def _as_date(value) -> date:
	return value if isinstance(value, date) else date.fromisoformat(str(value))
