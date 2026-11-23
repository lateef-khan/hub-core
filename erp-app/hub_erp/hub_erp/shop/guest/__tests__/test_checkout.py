# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import checkout as module


class Capped(Exception):
	pass


@pytest.fixture
def site():
	"""A shopper whose Customer CUST-1 has the details in, and Webshop's place_order as a mock."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "webshop_place_order", return_value="SO-1") as webshop,
		mock.patch.object(module, "require_shopper", return_value="abc@guest.invalid"),
		mock.patch.object(module, "shopper_customer", return_value="CUST-1"),
		mock.patch.object(module, "details_ready", return_value=True) as ready,
		mock.patch.object(module, "order_link", return_value="https://shop.test/guest-order?x"),
		mock.patch.object(module, "order_link_days", return_value=60),
		mock.patch.object(module, "add_to_date"),
		mock.patch.object(module, "now_datetime"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.throw.side_effect = lambda message, *_: (_ for _ in ()).throw(Exception(message))
		frappe.session = SimpleNamespace(user="abc@guest.invalid")
		frappe.db.get_value.side_effect = lambda doctype, name, field: {
			"hub_erp_guest_email": "ann@example.com",
			"customer_name": "Ann Lee",
		}[field]
		frappe.db.count.return_value = 0
		frappe.db.exists.return_value = None
		frappe.get_all.return_value = []
		yield SimpleNamespace(frappe=frappe, webshop=webshop, ready=ready)


def test_a_signed_in_customer_gets_webshops_place_order_and_nothing_else(site):
	site.frappe.session.user = "buyer@example.com"

	assert module.place_order() == "SO-1"

	site.webshop.assert_called_once_with()
	site.frappe.db.set_value.assert_not_called()
	site.frappe.sendmail.assert_not_called()


def test_a_shoppers_order_gets_the_guests_email_a_user_and_the_order_mail(site):
	assert module.place_order() == "SO-1"

	site.frappe.db.set_value.assert_called_once_with(
		"Sales Order", "SO-1", "contact_email", "ann@example.com", update_modified=False
	)
	(user,), _ = site.frappe.get_doc.call_args
	assert user["email"] == "ann@example.com"
	assert user["first_name"] == "Ann Lee"
	assert user["send_welcome_email"] == 0
	mail = site.frappe.sendmail.call_args.kwargs
	assert mail["recipients"] == ["ann@example.com"]
	assert mail["template"] == "guest_order"
	assert mail["args"] == {"order": "SO-1", "link": "https://shop.test/guest-order?x", "days": 60}


def test_a_shopper_cannot_place_an_order_before_the_details_are_in(site):
	site.ready.return_value = False

	with pytest.raises(Exception, match="Enter your email and address first."):
		module.place_order()

	site.webshop.assert_not_called()


def test_an_email_with_three_orders_in_the_last_hour_may_not_order_again(site):
	site.frappe.db.count.return_value = 3

	with pytest.raises(Exception, match="Too many orders for this email address"):
		module.place_order()

	site.webshop.assert_not_called()


def test_an_email_with_two_orders_in_the_last_hour_may_still_order(site):
	site.frappe.db.count.return_value = 2

	assert module.place_order() == "SO-1"


def test_a_user_that_exists_for_the_email_is_left_as_it_is(site):
	site.frappe.db.exists.return_value = "ann@example.com"

	module.place_order()

	site.frappe.get_doc.assert_not_called()


def test_a_mail_that_cannot_be_queued_does_not_undo_the_order(site):
	site.frappe.sendmail.side_effect = RuntimeError("no mail server")

	assert module.place_order() == "SO-1"

	site.frappe.log_error.assert_called_once()


def test_frappes_cap_on_new_users_does_not_undo_the_order_or_stop_its_mail(site):
	site.frappe.ValidationError = Capped
	site.frappe.get_doc.return_value.insert.side_effect = Capped("Throttled")

	assert module.place_order() == "SO-1"

	site.frappe.log_error.assert_called_once()
	site.frappe.sendmail.assert_called_once()
