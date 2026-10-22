# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import cleanup as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "add_days", return_value="CUTOFF"),
		mock.patch.object(module, "now_datetime"),
	):
		frappe.db.exists.return_value = None
		yield frappe


def exists_for(*doctypes):
	"""A frappe.db.exists that finds a row only in these DocTypes."""
	return lambda doctype, filters: "row" if doctype in doctypes else None


def test_a_customer_with_no_order_no_submitted_quotation_and_a_still_cart_is_unused(site):
	assert module.is_unused("CUST-1", "CUTOFF") is True


@pytest.mark.parametrize("doctype", ["Sales Order", "Quotation", "Payment Request"])
def test_a_customer_that_ordered_or_paid_is_never_unused(site, doctype):
	site.db.exists.side_effect = exists_for(doctype)

	assert module.is_unused("CUST-1", "CUTOFF") is False


def test_a_cart_changed_since_the_cutoff_keeps_its_customer(site):
	seen = []

	def exists(doctype, filters):
		seen.append(filters)
		return "row" if filters.get("modified") else None

	site.db.exists.side_effect = exists

	assert module.is_unused("CUST-1", "CUTOFF") is False
	assert seen[-1] == {"party_name": "CUST-1", "modified": [">", "CUTOFF"]}


def test_the_job_deletes_a_stale_shopper_with_its_cart_address_contact_customer_and_user(site):
	site.get_all.side_effect = [
		["old@guest.invalid"],
		["QTN-1"],
		[
			SimpleNamespace(parent="ADDR-1", parenttype="Address"),
			SimpleNamespace(parent="CON-1", parenttype="Contact"),
		],
	]
	with mock.patch.object(module, "shopper_customer", return_value="CUST-1"):
		deleted = module.delete_stale_shoppers()

	assert deleted == ["old@guest.invalid"]
	assert [call.args for call in site.delete_doc.call_args_list] == [
		("Quotation", "QTN-1"),
		("Address", "ADDR-1"),
		("Contact", "CON-1"),
		("Customer", "CUST-1"),
		("User", "old@guest.invalid"),
	]
	site.db.commit.assert_called_once_with()


def test_the_job_keeps_a_shopper_that_ordered(site):
	site.get_all.side_effect = [["buyer@guest.invalid"]]
	site.db.exists.side_effect = exists_for("Sales Order")
	with mock.patch.object(module, "shopper_customer", return_value="CUST-1"):
		assert module.delete_stale_shoppers() == []

	site.delete_doc.assert_not_called()


def test_the_job_deletes_a_shopper_that_never_added_anything(site):
	site.get_all.side_effect = [["idle@guest.invalid"]]
	with mock.patch.object(module, "shopper_customer", return_value=None):
		assert module.delete_stale_shoppers() == ["idle@guest.invalid"]

	assert [call.args for call in site.delete_doc.call_args_list] == [("User", "idle@guest.invalid")]


def test_one_shopper_that_cannot_be_deleted_does_not_stop_the_next(site):
	site.get_all.side_effect = [["a@guest.invalid", "b@guest.invalid"]]
	site.delete_doc.side_effect = [RuntimeError("locked"), None]
	with mock.patch.object(module, "shopper_customer", return_value=None):
		assert module.delete_stale_shoppers() == ["b@guest.invalid"]

	site.db.rollback.assert_called_once_with()
	site.log_error.assert_called_once()
