# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usage import job as module
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.stock_warehouse import StockWarehouse
from hub_erp.usage.types.usage_settings import UsageSettings

TODAY = date(2026, 10, 19)
NOW = datetime(2026, 10, 19, 3, 0)


STOCK = StockWarehouse(name="Stock", company="Acme", lft=1, rgt=6)


def item(name, lead_time_days=0, monthly_usage=0, usage_from=None):
	return SimpleNamespace(
		name=name, lead_time_days=lead_time_days, monthly_usage=monthly_usage, usage_from=usage_from
	)


@pytest.fixture
def site():
	settings = UsageSettings(
		usage_months=6,
		cover_months=6,
		add_lead_time_demand=False,
		stock_entry_types=("Material Issue",),
		stock_warehouse=STOCK,
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "read_usage_settings", return_value=settings),
		mock.patch.object(module, "outflows_in_window") as outflows,
		mock.patch.object(module, "sync_reorder_rows", return_value=(set(), set())) as reorder,
		mock.patch.object(module, "nowdate", return_value="2026-10-19"),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(module, "now_datetime", return_value=NOW),
	):
		outflows.return_value = {"P1": Outflow(60, date(2026, 5, 1))}
		yield SimpleNamespace(frappe=frappe, outflows=outflows, reorder=reorder)


def written(site):
	return {call.args[1]: call.args[2] for call in site.frappe.db.set_value.call_args_list}


def test_the_window_is_the_usage_months_back_from_today(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.outflows.call_args.args[1:] == (date(2026, 4, 19), TODAY)


def test_an_item_gets_its_usage_and_an_item_with_no_outflow_stays_at_zero(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	assert module.recompute_usage() == (1, 0)
	assert written(site) == {
		"P1": {"monthly_usage": 10, "usage_from": date(2026, 5, 1), "usage_updated_on": NOW}
	}
	assert site.frappe.db.set_value.call_args.kwargs == {"update_modified": False}


def test_the_reorder_rows_get_the_usage_of_every_enabled_stock_item(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	module.recompute_usage()
	warehouse, usages = site.reorder.call_args.args
	assert warehouse == STOCK
	assert {name: (u.reorder_level, u.reorder_qty) for name, u in usages.items()} == {
		"P1": (60, 60),
		"P2": (0, 0),
	}


def test_an_item_counts_once_when_both_the_item_and_its_reorder_row_changed(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	site.reorder.return_value = ({"P1", "P2"}, set())
	assert module.recompute_usage() == (2, 0)


def test_a_second_run_writes_nothing(site):
	site.frappe.get_all.return_value = [item("P1", monthly_usage=10, usage_from="2026-05-01"), item("P2")]
	assert module.recompute_usage() == (0, 0)
	site.frappe.db.set_value.assert_not_called()
	site.frappe.log_error.assert_not_called()


def test_an_item_that_lost_its_outflow_goes_back_to_zero(site):
	site.outflows.return_value = {}
	site.frappe.get_all.return_value = [item("P1", monthly_usage=10, usage_from="2026-05-01")]
	assert module.recompute_usage() == (1, 0)
	assert written(site)["P1"] == {"monthly_usage": 0, "usage_from": None, "usage_updated_on": NOW}


def test_the_skipped_items_are_counted_and_named_in_an_error_log(site):
	site.frappe.get_all.return_value = [item("P1", monthly_usage=10, usage_from="2026-05-01"), item("P2")]
	site.reorder.return_value = (set(), {"P2", "P1"})
	assert module.recompute_usage() == (0, 2)
	site.frappe.log_error.assert_called_once()
	assert site.frappe.log_error.call_args.kwargs["message"].endswith(": P1, P2")


def test_the_message_says_how_many_items_changed_and_how_many_were_skipped(site):
	with mock.patch.object(module, "recompute_usage", return_value=(3, 1)):
		module.recompute_and_tell()
	assert site.frappe.publish_realtime.call_args.args[1] == (
		"Usage recomputed. 3 item(s) changed, 1 skipped (see the Error Log)."
	)


def test_a_site_with_no_stock_warehouse_gets_no_reorder_rows(site):
	site.reorder.reset_mock()
	site.frappe.get_all.return_value = [item("P1")]
	with mock.patch.object(module, "read_usage_settings") as read:
		read.return_value = UsageSettings(6, 6, False, ("Material Issue",), None)
		module.recompute_usage()
	site.reorder.assert_not_called()


def test_only_enabled_stock_items_are_read(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.frappe.get_all.call_args.kwargs["filters"] == {"is_stock_item": 1, "disabled": 0}
