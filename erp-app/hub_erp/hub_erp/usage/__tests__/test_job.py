# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.usage import job as module
from hub_erp.usage.types.outflow import Outflow
from hub_erp.usage.types.usage_settings import UsageSettings

TODAY = date(2026, 10, 19)
NOW = datetime(2026, 10, 19, 3, 0)


def item(name, lead_time_days=0, monthly_usage=0, order_point=0, usage_from=None):
	return SimpleNamespace(
		name=name,
		lead_time_days=lead_time_days,
		monthly_usage=monthly_usage,
		order_point=order_point,
		usage_from=usage_from,
	)


@pytest.fixture
def site():
	settings = UsageSettings(
		usage_months=6,
		cover_months=6,
		add_lead_time_demand=False,
		stock_entry_types=("Material Issue",),
		stock_warehouse=None,
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_usage_settings", return_value=settings),
		mock.patch.object(module, "outflows_in_window") as outflows,
		mock.patch.object(module, "nowdate", return_value="2026-10-19"),
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(module, "now_datetime", return_value=NOW),
	):
		outflows.return_value = {"P1": Outflow(60, date(2026, 5, 1))}
		yield SimpleNamespace(frappe=frappe, outflows=outflows)


def written(site):
	return {call.args[1]: call.args[2] for call in site.frappe.db.set_value.call_args_list}


def test_the_window_is_the_usage_months_back_from_today(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.outflows.call_args.args[1:] == (date(2026, 4, 19), TODAY)


def test_an_item_gets_its_usage_and_an_item_with_no_outflow_stays_at_zero(site):
	site.frappe.get_all.return_value = [item("P1"), item("P2")]
	assert module.recompute_usage() == 1
	assert written(site) == {
		"P1": {
			"monthly_usage": 10,
			"order_point": 60,
			"usage_from": date(2026, 5, 1),
			"usage_updated_on": NOW,
		}
	}
	assert site.frappe.db.set_value.call_args.kwargs == {"update_modified": False}


def test_a_second_run_writes_nothing(site):
	site.frappe.get_all.return_value = [
		item("P1", monthly_usage=10, order_point=60, usage_from="2026-05-01"),
		item("P2"),
	]
	assert module.recompute_usage() == 0
	site.frappe.db.set_value.assert_not_called()


def test_an_item_that_lost_its_outflow_goes_back_to_zero(site):
	site.outflows.return_value = {}
	site.frappe.get_all.return_value = [item("P1", monthly_usage=10, order_point=60, usage_from="2026-05-01")]
	assert module.recompute_usage() == 1
	assert written(site)["P1"] == {
		"monthly_usage": 0,
		"order_point": 0,
		"usage_from": None,
		"usage_updated_on": NOW,
	}


def test_only_enabled_stock_items_are_read(site):
	site.frappe.get_all.return_value = []
	module.recompute_usage()
	assert site.frappe.get_all.call_args.kwargs["filters"] == {"is_stock_item": 1, "disabled": 0}
