# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.retiring import warning as module


def purchase_order(name, docstatus, status):
	return SimpleNamespace(name=name, docstatus=docstatus, status=status)


def item(is_new=False, is_purchase_item=0, changed=True):
	return SimpleNamespace(
		name="P1",
		is_new=lambda: is_new,
		is_purchase_item=is_purchase_item,
		has_value_changed=lambda _field: changed,
	)


@pytest.fixture
def site():
	"""A site where P1 is on four Purchase Orders: a draft, one still to receive, a completed one and one that is closed."""
	state = SimpleNamespace(
		orders=[
			purchase_order("PO-1", 0, "Draft"),
			purchase_order("PO-2", 1, "To Receive and Bill"),
			purchase_order("PO-3", 1, "Completed"),
			purchase_order("PO-4", 1, "Closed"),
		]
	)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "get_link_to_form", side_effect=lambda doctype, name: f"[{name}]"),
	):
		frappe.get_all.side_effect = lambda doctype, or_filters, **_kwargs: [
			order
			for order in state.orders
			if order.docstatus == or_filters[0][2] or order.status in or_filters[1][2]
		]
		frappe.bold.side_effect = lambda text: f"<b>{text}</b>"
		state.frappe = frappe
		yield state


def shown(site):
	return site.frappe.msgprint.call_args.args[0]


def test_retiring_a_part_names_the_draft_and_the_open_orders_and_not_the_done_ones(site):
	module.warn_of_open_orders(item())
	message = shown(site)
	assert "[PO-1] (Draft)" in message
	assert "[PO-2] (Submitted)" in message
	assert "PO-3" not in message
	assert "PO-4" not in message
	assert site.frappe.msgprint.call_args.kwargs["indicator"] == "orange"


def test_the_warning_does_not_block_the_save(site):
	module.warn_of_open_orders(item())
	site.frappe.throw.assert_not_called()


def test_a_part_with_no_open_order_gets_no_warning(site):
	site.orders = [purchase_order("PO-3", 1, "Completed")]
	module.warn_of_open_orders(item())
	site.frappe.msgprint.assert_not_called()


def test_a_save_that_leaves_allow_purchase_alone_gets_no_warning(site):
	module.warn_of_open_orders(item(changed=False))
	site.frappe.msgprint.assert_not_called()


def test_turning_allow_purchase_on_gets_no_warning(site):
	module.warn_of_open_orders(item(is_purchase_item=1))
	site.frappe.msgprint.assert_not_called()


def test_a_new_item_gets_no_warning(site):
	module.warn_of_open_orders(item(is_new=True))
	site.frappe.msgprint.assert_not_called()


def test_a_long_list_shows_the_first_twenty_and_counts_the_rest(site):
	site.orders = [purchase_order(f"PO-{n}", 0, "Draft") for n in range(23)]
	module.warn_of_open_orders(item())
	assert "[PO-19] (Draft)" in shown(site)
	assert "PO-20" not in shown(site)
	assert "and 3 more" in shown(site)
