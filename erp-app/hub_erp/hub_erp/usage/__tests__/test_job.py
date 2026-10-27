# License: MIT

from dataclasses import replace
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


def item(
	name,
	lead_time_days=0,
	daily_usage=0,
	usage_from=None,
	is_purchase_item=1,
	end_of_life=None,
	safety_stock=0,
):
	return SimpleNamespace(
		name=name,
		lead_time_days=lead_time_days,
		safety_stock=safety_stock,
		daily_usage=daily_usage,
		usage_from=usage_from,
		is_purchase_item=is_purchase_item,
		end_of_life=end_of_life,
	)


@pytest.fixture
def site():
	settings = UsageSettings(
		usage_days=60,
		cover_days=30,
		safety_days=30,
		add_lead_time_demand=False,
		stock_entry_types=("Material Issue",),
		stock_warehouse=STOCK,
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_usage_settings", return_value=settings),
		mock.patch.object(module, "outflows_in_window") as outflows,
		mock.patch.object(module, "sync_reorder_rows", return_value=set()) as reorder,
		mock.patch.object(module, "nowdate", return_value="2026-10-19"),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(module, "now_datetime", return_value=NOW),
	):
		outflows.return_value = {"P1": Outflow(60, date(2026, 5, 1))}
		yield SimpleNamespace(frappe=frappe, outflows=outflows, reorder=reorder, settings=settings)


def written(site):
	return {call.args[1]: call.args[2] for call in site.frappe.db.set_value.call_args_list}


def test_the_window_is_the_usage_days_ending_today(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.outflows.call_args.args[1:] == (date(2026, 8, 21), TODAY)


def test_an_item_gets_its_usage_and_an_item_with_no_outflow_stays_at_zero(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	assert module.recompute_usage() == 1
	assert written(site) == {
		"P1": {"daily_usage": 1, "usage_from": date(2026, 5, 1), "usage_updated_on": NOW}
	}
	assert site.frappe.db.set_value.call_args.kwargs == {"update_modified": False}


def test_the_reorder_rows_get_the_usage_of_every_enabled_stock_item(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	module.recompute_usage()
	warehouse, usages, retiring = site.reorder.call_args.args
	assert (warehouse, retiring) == (STOCK, set())
	assert {name: (u.reorder_level, u.reorder_qty) for name, u in usages.items()} == {
		"P1": (30, 30),
		"P2": (0, 0),
	}


def test_the_safety_stock_of_an_item_is_added_to_its_reorder_level(site):
	site.frappe.get_all.return_value = [item("P1", safety_stock=10)]
	module.recompute_usage()
	usages = site.reorder.call_args.args[1]
	assert (usages["P1"].reorder_level, usages["P1"].reorder_qty) == (40, 30)


def test_in_the_erpnext_default_mode_the_usage_is_written_and_the_reorder_rows_are_left_alone(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	by_hand = replace(site.settings, reorder_from_usage=False)
	with mock.patch.object(module, "read_usage_settings", return_value=by_hand):
		assert module.recompute_usage() == 1
	assert written(site) == {
		"P1": {"daily_usage": 1, "usage_from": date(2026, 5, 1), "usage_updated_on": NOW}
	}
	site.reorder.assert_not_called()


def test_an_item_counts_once_when_both_the_item_and_its_reorder_row_changed(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	site.reorder.return_value = {"P1", "P2"}
	assert module.recompute_usage() == 2


def test_a_second_run_writes_nothing(site):
	site.frappe.get_all.return_value = [item("P1", daily_usage=1, usage_from="2026-05-01"), item("P2")]
	assert module.recompute_usage() == 0
	site.frappe.db.set_value.assert_not_called()


def test_an_item_that_lost_its_outflow_goes_back_to_zero(site):
	site.outflows.return_value = {}
	site.frappe.get_all.return_value = [item("P1", daily_usage=1, usage_from="2026-05-01")]
	assert module.recompute_usage() == 1
	assert written(site)["P1"] == {"daily_usage": 0, "usage_from": None, "usage_updated_on": NOW}


NOT_SET = UsageSettings(60, 30, 30, False, ("Material Issue",), None)


def test_with_no_stock_warehouse_the_job_writes_nothing_and_says_why(site):
	site.frappe.get_all.return_value = [item("P1")]
	with mock.patch.object(module, "read_usage_settings", return_value=NOT_SET):
		assert module.recompute_usage() == 0
	site.outflows.assert_not_called()
	site.reorder.assert_not_called()
	site.frappe.db.set_value.assert_not_called()
	site.frappe.logger.return_value.error.assert_called_once_with(
		"Buying Settings > Purchasing > Stock Warehouse is not set, so usage was not worked out."
	)


def test_the_button_refuses_with_no_stock_warehouse(site):
	site.frappe.throw.side_effect = RuntimeError
	with (
		mock.patch.object(module, "read_usage_settings", return_value=NOT_SET),
		pytest.raises(RuntimeError),
	):
		module.enqueue_recompute()
	site.frappe.enqueue.assert_not_called()


def test_the_button_runs_the_job_in_the_background_when_the_stock_warehouse_is_set(site):
	module.enqueue_recompute()
	assert site.frappe.enqueue.call_args.args == ("hub_erp.usage.job.recompute_and_tell",)


def test_only_enabled_stock_items_are_read(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.frappe.get_all.call_args.kwargs["filters"] == {"is_stock_item": 1, "disabled": 0}


def test_a_retiring_item_keeps_its_usage_but_its_reorder_row_is_deleted(site):
	site.frappe.get_all.return_value = [item("P1", is_purchase_item=0), item("P2")]
	module.recompute_usage()
	# 60 over 60 days is 1 a day, written to the Item as for any other.
	assert written(site)["P1"] == {
		"daily_usage": 1,
		"usage_from": date(2026, 5, 1),
		"usage_updated_on": NOW,
	}
	_warehouse, usages, retiring = site.reorder.call_args.args
	assert (set(usages), retiring) == ({"P2"}, {"P1"})


def test_an_item_past_its_end_of_life_is_left_alone(site):
	site.frappe.get_all.return_value = [
		item("P1", end_of_life=date(2026, 10, 18)),
		item("P2", end_of_life=date(2026, 10, 19)),
		item("P3", end_of_life="0000-00-00"),
	]
	module.recompute_usage()
	# The End of Life of today counts as past, as in ERPNext. Only P3 is read, and it has no outflow.
	assert written(site) == {}
	assert set(site.reorder.call_args.args[1]) == {"P3"}


def test_an_item_whose_end_of_life_is_ahead_is_kept(site):
	site.frappe.get_all.return_value = [item("P1", end_of_life=date(2026, 10, 20))]
	module.recompute_usage()
	assert set(written(site)) == {"P1"}
	assert set(site.reorder.call_args.args[1]) == {"P1"}


def test_in_the_erpnext_default_mode_a_retiring_item_keeps_its_usage_and_its_typed_reorder_rows(site):
	site.frappe.get_all.return_value = [item("P1", is_purchase_item=0)]
	by_hand = replace(site.settings, reorder_from_usage=False)
	with mock.patch.object(module, "read_usage_settings", return_value=by_hand):
		module.recompute_usage()
	assert written(site)["P1"]["daily_usage"] == 1
	site.reorder.assert_not_called()
