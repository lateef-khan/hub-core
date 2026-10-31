# License: MIT

from unittest import mock

import pytest

from hub_erp.shipping import settings as module


@pytest.fixture
def stored():
	values = {}
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_single_value.side_effect = lambda doctype, field: values.get((doctype, field))
		yield values, frappe


def test_a_blank_setting_ships_whole_orders_and_fills_whole_orders_first(stored):
	assert module.part_shipments_allowed() is False
	assert module.fill_whole_orders_first() is True


def test_the_company_choices_are_read_from_stock_settings(stored):
	values, _frappe = stored
	values[("Stock Settings", "ship_queue_partly_reserved")] = "Allow part shipments"
	values[("Stock Settings", "ship_queue_restock_reserve")] = "Spread in queue order"
	assert module.part_shipments_allowed() is True
	assert module.fill_whole_orders_first() is False


def settings_doc(before, after):
	doc = mock.Mock()
	doc.get.side_effect = {"ship_queue_partly_reserved": after}.get
	if before is None:
		doc.get_doc_before_save.return_value = None
	else:
		doc.get_doc_before_save.return_value.get.side_effect = {"ship_queue_partly_reserved": before}.get
	return doc


def test_a_new_rule_for_partly_reserved_orders_restages_every_open_order(stored):
	_values, frappe = stored
	module.on_stock_settings_update(settings_doc("Ship whole orders only", "Allow part shipments"))
	assert frappe.enqueue.call_args.args == ("hub_erp.shipping.orders.refresh_open_orders",)


def test_saving_stock_settings_with_the_same_rule_restages_nothing(stored):
	_values, frappe = stored
	module.on_stock_settings_update(settings_doc("Allow part shipments", "Allow part shipments"))
	frappe.enqueue.assert_not_called()
