# License: MIT
"""The outflow query, run on an in-memory SQLite database that holds the few ERPNext tables it reads."""

import re
import sqlite3
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usage import outflows as module
from hub_erp.usage.types.stock_warehouse import StockWarehouse
from hub_erp.usage.types.usage_settings import UsageSettings

START, END = date(2026, 4, 19), date(2026, 10, 19)

# The Warehouse tree: "Stock" holds the shelves "A" and "B". "Production" is outside it.
WAREHOUSES = [("Stock", 1, 6), ("A", 2, 3), ("B", 4, 5), ("Production", 7, 8)]
STOCK = StockWarehouse(name="Stock", company="Acme", lft=1, rgt=6)


def ledger_row(voucher_type, qty, warehouse="A", day="2026-08-01", item="P1", cancelled=0, no="V1", row="R1"):
	return (item, warehouse, day, voucher_type, no, row, qty, cancelled)


@pytest.fixture
def database():
	db = sqlite3.connect(":memory:")
	db.row_factory = sqlite3.Row
	db.executescript(
		"""
		CREATE TABLE `tabWarehouse` (name TEXT, lft INT, rgt INT);
		CREATE TABLE `tabStock Ledger Entry` (item_code TEXT, warehouse TEXT, posting_date TEXT,
			voucher_type TEXT, voucher_no TEXT, voucher_detail_no TEXT, actual_qty REAL, is_cancelled INT);
		CREATE TABLE `tabStock Entry` (name TEXT, stock_entry_type TEXT);
		CREATE TABLE `tabStock Entry Detail` (name TEXT, t_warehouse TEXT);
		"""
	)
	db.executemany("INSERT INTO `tabWarehouse` VALUES (?, ?, ?)", WAREHOUSES)

	def sql(query, values, as_dict=False):
		named = re.sub(r"%\((\w+)\)s", r":\1", query)
		params = {
			key: value.isoformat() if isinstance(value, date) else value for key, value in values.items()
		}
		return [dict(row) for row in db.execute(named, params)]

	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.sql.side_effect = sql
		yield SimpleNamespace(db=db)


def add_ledger(database, *rows):
	database.db.executemany("INSERT INTO `tabStock Ledger Entry` VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)


def add_stock_entry(database, name, entry_type, target=None):
	database.db.execute("INSERT INTO `tabStock Entry` VALUES (?, ?)", (name, entry_type))
	database.db.execute("INSERT INTO `tabStock Entry Detail` VALUES (?, ?)", (f"{name}-row", target))


def settings(*types, stock_warehouse=STOCK) -> UsageSettings:
	return UsageSettings(
		usage_months=6,
		cover_months=6,
		add_lead_time_demand=False,
		stock_entry_types=types,
		stock_warehouse=stock_warehouse,
	)


def quantity(database, *types, item="P1"):
	found = module.outflows_in_window(settings(*types), START, END).get(item)
	return found.quantity if found else None


def test_deliveries_invoices_and_pos_sales_count_what_left(database):
	add_ledger(
		database,
		ledger_row("Delivery Note", -30, day="2026-06-01"),
		ledger_row("Sales Invoice", -20, day="2026-07-01"),
		ledger_row("POS Invoice", -10, day="2026-08-01"),
	)
	found = module.outflows_in_window(settings(), START, END)["P1"]
	assert (found.quantity, found.first_date) == (60, date(2026, 6, 1))


def test_a_material_issue_counts_only_while_its_type_is_in_the_setting(database):
	add_ledger(
		database, ledger_row("Delivery Note", -60), ledger_row("Stock Entry", -7, no="SE1", row="SE1-row")
	)
	add_stock_entry(database, "SE1", "Material Issue")
	assert quantity(database, "Material Issue") == 67
	assert quantity(database) == 60


def test_a_move_between_two_shelves_inside_the_stock_warehouse_adds_nothing(database):
	add_ledger(database, ledger_row("Stock Entry", -50, no="SE1", row="SE1-row"))
	add_stock_entry(database, "SE1", "Material Transfer", target="B")
	assert quantity(database, "Material Transfer") is None


def test_a_transfer_to_a_warehouse_outside_adds_its_quantity(database):
	add_ledger(
		database, ledger_row("Delivery Note", -60), ledger_row("Stock Entry", -5, no="SE1", row="SE1-row")
	)
	add_stock_entry(database, "SE1", "Material Transfer", target="Production")
	assert quantity(database, "Material Transfer") == 65
	assert quantity(database, "Material Issue") == 60


def test_rows_that_do_not_count_add_nothing(database):
	add_ledger(
		database,
		ledger_row("Delivery Note", -100, cancelled=1, day="2026-05-01"),
		ledger_row("Stock Reconciliation", -9),
		ledger_row("Purchase Receipt", -4),
		ledger_row("Delivery Note", 3),
		ledger_row("Delivery Note", -6, warehouse="Production"),
		ledger_row("Delivery Note", -8, day="2026-04-18"),
		ledger_row("Delivery Note", -2, day="2026-10-20"),
	)
	assert module.outflows_in_window(settings("Material Issue"), START, END) == {}


def test_the_first_and_last_day_of_the_window_count(database):
	add_ledger(
		database,
		ledger_row("Delivery Note", -1, day="2026-04-19"),
		ledger_row("Delivery Note", -2, day="2026-10-19"),
	)
	found = module.outflows_in_window(settings(), START, END)["P1"]
	assert (found.quantity, found.first_date) == (3, START)


def test_a_site_with_no_stock_warehouse_counts_nothing(database):
	add_ledger(database, ledger_row("Delivery Note", -60))
	assert module.outflows_in_window(settings(stock_warehouse=None), START, END) == {}
