# License: MIT

from html import escape
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import order_link as module

NOW = 1_000_000
EXP = str(NOW + 10)


class Denied(Exception):
	pass


def sign(params):
	"""Stands in for the framework's get_signed_params: the signature depends on every parameter."""
	query = "&".join(f"{key}={value}" for key, value in params.items())
	return f"{query}&_signature=SIG({query})"


def signature(order, exp):
	return sign({"order": order, "exp": exp}).rpartition("&_signature=")[2]


def item(name, qty, amount):
	return SimpleNamespace(item_name=name, qty=qty, get_formatted=lambda field, doc: amount)


def sales_order(name="SO-1", **changes):
	values = {
		"name": name,
		"docstatus": 1,
		"status": "To Deliver and Bill",
		"per_billed": 0,
		"advance_paid": 0,
		"rounded_total": 50,
		"grand_total": 50,
		"items": [item("Belt <B>", 2, "$50.00")],
		**changes,
	}
	totals = {"net_total": "$50.00", "total_taxes_and_charges": "$0.00", "grand_total": "$50.00"}
	return SimpleNamespace(**values, get_formatted=lambda field: totals[field])


@pytest.fixture
def site():
	"""A guest with a link for SO-1, whose Customer CUST-1 carries the email the guest typed and belongs to the
	shopper abc@guest.invalid, in a shop that takes payment at checkout. The shopper has no Portal User row and the
	Customer is in no Guest Customer Group: neither decides whether the order is a guest's."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_signed_params", side_effect=sign),
		mock.patch.object(module, "get_url", side_effect=lambda path: "https://shop.test" + path),
		mock.patch.object(module, "order_link_days", return_value=60),
		mock.patch.object(module, "time") as clock,
		mock.patch.object(module, "cint", int),
		mock.patch.object(module, "flt", float),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		clock.time.return_value = NOW
		frappe.PermissionError = Denied
		frappe.throw.side_effect = lambda message, exc=Exception: (_ for _ in ()).throw(exc(message))
		frappe.session = SimpleNamespace(user="Guest", data={})
		frappe.local = SimpleNamespace(response={}, login_manager=mock.Mock())
		frappe.form_dict = {"_signature": signature("SO-1", EXP)}
		frappe.db.get_value.side_effect = lambda doctype, name, field: {
			("Sales Order", "SO-1", "customer"): "CUST-1",
			("Sales Order", "SO-2", "customer"): "CUST-2",
			("Customer", "CUST-1", "hub_erp_guest_email"): "ann@example.com",
		}.get((doctype, name, field))
		frappe.db.get_single_value.return_value = 1
		frappe.get_doc.side_effect = lambda doctype, name: sales_order(name)
		yield SimpleNamespace(frappe=frappe)


def page(site):
	"""The title and the html of the page the visitor sees."""
	site.frappe.respond_as_web_page.assert_called_once()
	call = site.frappe.respond_as_web_page.call_args
	return call.args[0], call.args[1], call.kwargs


def test_the_link_names_the_order_and_expires_in_the_days_the_setting_gives(site):
	link = module.order_link("SO-1")

	exp = NOW + 60 * 24 * 60 * 60
	assert link == f"https://shop.test/guest-order?order=SO-1&exp={exp}&_signature=SIG(order=SO-1&exp={exp})"


def test_a_guest_with_a_valid_link_sees_that_one_order_read_only_and_gets_no_session(site):
	module.open_order("SO-1", EXP)

	site.frappe.local.login_manager.login_as.assert_not_called()
	assert site.frappe.session.user == "Guest"
	title, html, _kwargs = page(site)
	assert title == "Order SO-1"
	assert "Belt &lt;B&gt;" in html
	assert "$50.00" in html
	assert "To Deliver and Bill" in html
	assert [call.args for call in site.frappe.get_doc.call_args_list] == [("Sales Order", "SO-1")]


def test_the_pay_button_posts_the_links_own_order_expiry_and_signature(site):
	module.open_order("SO-1", EXP)

	_title, html, _kwargs = page(site)
	assert "action='/api/method/hub_erp.shop.payment.pay_guest_order'" in html
	assert "name='order' value='SO-1'" in html
	assert f"name='exp' value='{EXP}'" in html
	assert f"name='_signature' value='{escape(signature('SO-1', EXP))}'" in html


@pytest.mark.parametrize(
	"changes",
	[{"advance_paid": 50}, {"per_billed": 100}, {"status": "Closed"}, {"docstatus": 2}],
)
def test_an_order_that_is_paid_billed_closed_or_cancelled_shows_no_pay_button(site, changes):
	site.frappe.get_doc.side_effect = lambda doctype, name: sales_order(name, **changes)

	module.open_order("SO-1", EXP)

	assert "pay_guest_order" not in page(site)[1]


def test_a_shop_that_does_not_take_payment_at_checkout_shows_no_pay_button(site):
	site.frappe.db.get_single_value.return_value = 0

	module.open_order("SO-1", EXP)

	assert "pay_guest_order" not in page(site)[1]


def test_a_link_past_its_expiry_is_refused(site):
	exp = str(NOW - 1)
	site.frappe.form_dict["_signature"] = signature("SO-1", exp)

	module.open_order("SO-1", exp)

	assert page(site)[2]["http_status_code"] == 403
	site.frappe.get_doc.assert_not_called()


def test_a_bad_signature_is_refused(site):
	site.frappe.form_dict["_signature"] = "forged"

	module.open_order("SO-1", EXP)

	assert page(site)[0] == "Invalid Link"
	site.frappe.get_doc.assert_not_called()


def test_a_signature_for_one_order_does_not_open_another(site):
	module.open_order("SO-2", EXP)

	assert page(site)[0] == "Invalid Link"
	site.frappe.get_doc.assert_not_called()


def test_an_order_of_a_customer_without_a_guest_email_is_refused_even_with_a_valid_signature(site):
	site.frappe.form_dict["_signature"] = signature("SO-2", EXP)

	module.open_order("SO-2", EXP)

	assert page(site)[0] == "Invalid Link"


def test_an_expiry_that_is_not_a_number_is_refused(site):
	site.frappe.form_dict["_signature"] = signature("SO-1", "tomorrow")

	module.open_order("SO-1", "tomorrow")

	assert page(site)[0] == "Invalid Link"


def test_someone_signed_in_who_may_read_the_order_goes_to_its_order_page(site):
	site.frappe.session.user = "buyer@example.com"
	site.frappe.has_website_permission.return_value = True

	module.open_order("SO-1", EXP)

	site.frappe.local.login_manager.login_as.assert_not_called()
	assert site.frappe.local.response == {"type": "redirect", "location": "/orders/SO-1"}


def test_someone_signed_in_who_may_not_read_the_order_stays_signed_in_and_is_told_to_sign_out(site):
	site.frappe.session.user = "other@example.com"
	site.frappe.has_website_permission.return_value = False

	module.open_order("SO-1", EXP)

	site.frappe.local.login_manager.login_as.assert_not_called()
	assert site.frappe.session.user == "other@example.com"
	_title, html, kwargs = page(site)
	assert "another shopper" in html
	assert "Belt" not in html
	assert kwargs["primary_action"] == "/api/method/web_logout"
	site.frappe.db.set_value.assert_not_called()
	site.frappe.db.sql.assert_not_called()
	assert site.frappe.local.response == {}


def test_the_order_page_link_is_given_only_to_the_shopper_who_owns_the_order(site):
	customers = {"abc@guest.invalid": "CUST-1", "zzz@guest.invalid": "CUST-3"}
	with (
		mock.patch.object(module, "require_shopper", return_value="abc@guest.invalid"),
		mock.patch.object(module, "shopper_customer", side_effect=customers.get),
	):
		assert module.get_order_link("SO-1").startswith("https://shop.test/guest-order?order=SO-1")

	with (
		mock.patch.object(module, "require_shopper", return_value="zzz@guest.invalid"),
		mock.patch.object(module, "shopper_customer", side_effect=customers.get),
		pytest.raises(Denied),
	):
		module.get_order_link("SO-1")
