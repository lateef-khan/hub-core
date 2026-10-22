# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import payment as module


class Denied(Exception):
	pass


@pytest.fixture
def site():
	"""A customer in a session, ERPNext's Pay method as a mock, and a portal rule that lets them read SO-1 only."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "erpnext_make_payment_request") as erpnext,
		mock.patch.object(module, "system_permissions") as raised,
	):
		frappe.PermissionError = Denied
		frappe.throw.side_effect = lambda message, exc=Exception: (_ for _ in ()).throw(exc(message))
		frappe.session.user = "buyer@example.com"
		frappe.has_permission.return_value = False
		frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(
			doctype=doctype, name=name, get=lambda field: "payer@example.com"
		)
		frappe.has_website_permission.side_effect = lambda doc, ptype, user: doc.name == "SO-1"
		erpnext.return_value = {"name": "ACC-PRQ-1"}
		yield SimpleNamespace(frappe=frappe, erpnext=erpnext, raised=raised)


def test_a_user_with_erpnexts_rights_gets_erpnexts_method_with_all_their_arguments(site):
	site.frappe.has_permission.return_value = True

	module.make_payment_request(dt="Sales Order", dn="SO-2", party="C-9", submit_doc=0)

	site.erpnext.assert_called_once_with(dt="Sales Order", dn="SO-2", party="C-9", submit_doc=0)
	site.raised.assert_not_called()


def test_a_customer_pays_an_order_the_portal_rule_lets_them_read_with_raised_rights(site):
	module.make_payment_request(dt="Sales Order", dn="SO-1")

	site.erpnext.assert_called_once_with(
		dt="Sales Order",
		dn="SO-1",
		submit_doc=1,
		order_type="Shopping Cart",
		recipient_id="payer@example.com",
	)
	site.raised.assert_called_once_with()


def test_a_customer_cannot_pass_other_arguments_to_the_raised_call(site):
	module.make_payment_request(dt="Sales Order", dn="SO-1", party="C-OTHER", recipient_id="x@example.com")

	assert site.erpnext.call_args.kwargs == {
		"dt": "Sales Order",
		"dn": "SO-1",
		"submit_doc": 1,
		"order_type": "Shopping Cart",
		"recipient_id": "payer@example.com",
	}


def test_a_customer_cannot_pay_an_order_the_portal_rule_hides(site):
	with pytest.raises(Denied):
		module.make_payment_request(dt="Sales Order", dn="SO-2")

	site.erpnext.assert_not_called()


def test_a_supplier_cannot_make_a_payment_request_for_a_purchase_order_they_can_read(site):
	site.frappe.has_website_permission.side_effect = lambda doc, ptype, user: True

	with pytest.raises(Denied):
		module.make_payment_request(dt="Purchase Order", dn="PO-1")

	site.erpnext.assert_not_called()


def test_a_guest_cannot_pay(site):
	site.frappe.session.user = "Guest"

	with pytest.raises(Denied):
		module.make_payment_request(dt="Sales Order", dn="SO-1")


def test_a_payment_entry_is_made_with_raised_rights():
	"""`set_as_paid` makes a Payment Entry, which a customer's own rights do not allow."""
	steps = []

	class Raised:
		def __enter__(self):
			steps.append("raise")

		def __exit__(self, *_exc):
			steps.append("restore")

	base = module.WebshopPaymentRequest
	with (
		mock.patch.object(module, "system_permissions", Raised),
		mock.patch.object(base, "set_as_paid", lambda self: steps.append("set_as_paid") or "entry"),
	):
		result = module.PaymentRequest().set_as_paid()

	assert result == "entry"
	assert steps == ["raise", "set_as_paid", "restore"]
