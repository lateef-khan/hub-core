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
		mock.patch.object(module, "guest_customer_group", return_value="Guests") as group,
		mock.patch.object(module, "get_contact_name", return_value=None) as contact,
		mock.patch.object(module, "is_guest_customer", side_effect=lambda name: name.startswith("CUST-")),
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
		yield SimpleNamespace(frappe=frappe, webshop=webshop, ready=ready, group=group, contact=contact)


def inserted(site, doctype):
	"""The documents the order made of this DocType, as the dicts given to frappe.get_doc."""
	return [call.args[0] for call in site.frappe.get_doc.call_args_list if call.args[0]["doctype"] == doctype]


def email_of_accounts(site, customers):
	"""The guest's email is on a Contact linked to these Customers."""
	site.contact.return_value = "CON-DEALER"
	site.frappe.get_all.side_effect = lambda doctype, **kwargs: {
		"Contact Email": ["CON-DEALER"],
		"Dynamic Link": list(customers),
		"Portal User": [],
	}[doctype]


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
	(user,) = inserted(site, "User")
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

	assert inserted(site, "User") == []


def test_a_mail_that_cannot_be_queued_does_not_undo_the_order(site):
	site.frappe.sendmail.side_effect = RuntimeError("no mail server")

	assert module.place_order() == "SO-1"

	site.frappe.log_error.assert_called_once()


def test_frappes_cap_on_new_users_does_not_undo_the_order_or_stop_its_mail(site):
	site.frappe.ValidationError = Capped
	capped = SimpleNamespace(insert=mock.Mock(side_effect=Capped("Throttled")))
	site.frappe.get_doc.side_effect = lambda doc: capped if doc["doctype"] == "User" else mock.Mock()

	assert module.place_order() == "SO-1"

	site.frappe.log_error.assert_called_once()
	site.frappe.sendmail.assert_called_once()


def test_an_email_no_contact_has_gets_a_contact_linked_to_the_guests_customer(site):
	assert module.place_order() == "SO-1"

	(contact,) = inserted(site, "Contact")
	assert contact["first_name"] == "Ann Lee"
	assert contact["email_ids"] == [{"email_id": "ann@example.com", "is_primary": 1}]
	assert contact["links"] == [{"link_doctype": "Customer", "link_name": "CUST-1"}]


def test_an_email_that_has_a_contact_gets_no_second_one(site):
	site.contact.return_value = "CON-1"

	module.place_order()

	assert inserted(site, "Contact") == []


def test_an_email_of_an_accounts_contact_puts_a_note_on_the_order_and_the_guests_customer(site):
	email_of_accounts(site, ["Dealer Co"])

	assert module.place_order() == "SO-1"

	notes = inserted(site, "Comment")
	assert [(note["reference_doctype"], note["reference_name"]) for note in notes] == [
		("Sales Order", "SO-1"),
		("Customer", "CUST-1"),
	]
	assert {note["content"] for note in notes} == {"Same email as Dealer Co"}
	assert {note["comment_type"] for note in notes} == {"Info"}


def test_an_email_whose_user_signs_in_to_an_account_puts_a_note_naming_that_account(site):
	site.frappe.get_all.side_effect = lambda doctype, **kwargs: {
		"Contact Email": [],
		"Portal User": ["Dealer Co", "CUST-9"],
	}[doctype]

	module.place_order()

	assert {note["content"] for note in inserted(site, "Comment")} == {"Same email as Dealer Co"}


def test_an_email_only_other_guest_customers_have_gets_no_note(site):
	email_of_accounts(site, ["CUST-0"])

	module.place_order()

	assert inserted(site, "Comment") == []


def test_with_no_guest_customer_group_the_email_is_not_matched_and_gets_no_contact(site):
	site.group.return_value = None
	email_of_accounts(site, ["Dealer Co"])
	site.contact.return_value = None

	module.place_order()

	assert inserted(site, "Comment") == []
	assert inserted(site, "Contact") == []


def test_a_match_that_cannot_be_written_does_not_undo_the_order_or_stop_its_mail(site):
	insert = mock.Mock(side_effect=RuntimeError("locked"))
	site.frappe.get_doc.side_effect = lambda doc: (
		SimpleNamespace(insert=insert) if doc["doctype"] == "Contact" else mock.Mock()
	)

	assert module.place_order() == "SO-1"

	site.frappe.db.savepoint.assert_called_once_with(module.JOIN_SAVEPOINT)
	site.frappe.db.rollback.assert_called_once_with(save_point=module.JOIN_SAVEPOINT)
	site.frappe.clear_messages.assert_called_once()
	site.frappe.log_error.assert_called_once()
	site.frappe.sendmail.assert_called_once()
