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


@pytest.fixture
def guest_link(site):
	"""A Guest session with the signed link of SO-1, a guest's unpaid order, and a valid signature check."""
	site.frappe.session.user = "Guest"
	site.frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(
		doctype=doctype, name=name, get=lambda field: "guest@example.com"
	)
	with (
		mock.patch.object(
			module, "verified_order", side_effect=lambda order, exp: order == "SO-1"
		) as verified,
		mock.patch.object(module, "can_pay", return_value=True) as can_pay,
		mock.patch.object(module, "refuse") as refuse,
	):
		yield SimpleNamespace(**vars(site), verified=verified, can_pay=can_pay, refuse=refuse)


def test_a_guest_pays_the_links_order_with_raised_rights_and_the_orders_payer_email(guest_link):
	result = module.pay_guest_order("SO-1", "123")

	assert result == {"name": "ACC-PRQ-1"}
	guest_link.erpnext.assert_called_once_with(
		dt="Sales Order",
		dn="SO-1",
		submit_doc=1,
		order_type="Shopping Cart",
		recipient_id="guest@example.com",
	)
	guest_link.raised.assert_called_once_with()
	guest_link.refuse.assert_not_called()


def test_a_link_that_is_not_valid_makes_no_payment_request(guest_link):
	"""A bad or expired signature, or another order than the link's: `verified_order` says no."""
	module.pay_guest_order("SO-2", "123")

	guest_link.verified.assert_called_once_with("SO-2", "123")
	guest_link.refuse.assert_called_once_with()
	guest_link.erpnext.assert_not_called()
	guest_link.frappe.get_doc.assert_not_called()


def test_an_order_that_cannot_be_paid_makes_no_payment_request(guest_link):
	guest_link.can_pay.return_value = False

	module.pay_guest_order("SO-1", "123")

	guest_link.refuse.assert_called_once_with()
	guest_link.erpnext.assert_not_called()


def authorized_request():
	"""A Payment Request by email for SO-1."""
	request = module.PaymentRequest()
	request.reference_doctype = "Sales Order"
	request.reference_name = "SO-1"
	request.payment_channel = "Email"
	return request


@pytest.fixture
def authorized(site):
	"""Webshop's `on_payment_authorized` and `set_as_paid` as recorders, and SO-1 a guest's order."""
	steps = []
	base = module.WebshopPaymentRequest
	with (
		mock.patch.object(
			base,
			"on_payment_authorized",
			lambda self, status=None: steps.append(("webshop", status)) or "/me",
			create=True,
		),
		mock.patch.object(base, "set_as_paid", lambda self: steps.append("set_as_paid")),
		mock.patch.object(module, "is_guest_order", return_value=True) as is_guest_order,
		mock.patch.object(
			module, "order_link", side_effect=lambda order: f"https://shop.test/guest-order?order={order}"
		),
	):
		site.frappe.local.session = SimpleNamespace(user="Guest")
		yield SimpleNamespace(**vars(site), steps=steps, is_guest_order=is_guest_order)


def test_a_guests_payment_in_a_guest_session_marks_the_order_paid_and_goes_back_to_the_link(authorized):
	result = authorized_request().on_payment_authorized("Completed")

	assert result == "https://shop.test/guest-order?order=SO-1"
	assert authorized.steps == ["set_as_paid"]
	authorized.raised.assert_called_once_with()


def test_a_guests_payment_of_an_order_staff_asked_payment_for_marks_it_paid_and_shows_the_gateways_page(
	authorized,
):
	authorized.is_guest_order.return_value = False

	assert authorized_request().on_payment_authorized("Completed") is None
	assert authorized.steps == ["set_as_paid"]
	authorized.raised.assert_called_once_with()


@pytest.mark.parametrize(
	"case",
	["signed_in", "not_authorized", "phone", "invoice"],
)
def test_every_other_payment_goes_to_webshop_as_before(authorized, case):
	request = authorized_request()
	status = "Completed"
	if case == "signed_in":
		authorized.frappe.local.session.user = "buyer@example.com"
	elif case == "not_authorized":
		status = "Failed"
	elif case == "phone":
		request.payment_channel = "Phone"
	else:
		request.reference_doctype = "Sales Invoice"

	assert request.on_payment_authorized(status) == "/me"
	assert authorized.steps == [("webshop", status)]
