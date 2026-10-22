# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop.guest import claim as module


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.session = SimpleNamespace(user="Ann.Lee@Example.com")
		frappe.get_all.return_value = ["CUST-1", "CUST-2"]
		frappe.db.exists.return_value = None
		frappe.get_doc.side_effect = lambda doctype, name: SimpleNamespace(
			name=name, flags=SimpleNamespace(), append=mock.Mock(), save=mock.Mock()
		)
		yield frappe


def test_signing_in_links_the_guest_customers_that_carry_that_email(site):
	module.claim_guest_orders()

	site.get_all.assert_called_once_with(
		"Customer", filters={"hub_erp_guest_email": "ann.lee@example.com"}, pluck="name"
	)


def test_each_guest_customer_gets_the_user_as_a_portal_user_once(site):
	docs = []

	def get_doc(doctype, name):
		doc = SimpleNamespace(name=name, flags=SimpleNamespace(), append=mock.Mock(), save=mock.Mock())
		docs.append(doc)
		return doc

	site.get_doc.side_effect = get_doc

	module.claim_guest_orders()

	assert [doc.name for doc in docs] == ["CUST-1", "CUST-2"]
	for doc in docs:
		doc.append.assert_called_once_with("portal_users", {"user": "Ann.Lee@Example.com"})
		doc.save.assert_called_once_with()


def test_the_links_are_committed_because_an_email_link_sign_in_is_a_get(site):
	module.claim_guest_orders()

	site.db.commit.assert_called_once_with()


def test_a_customer_the_user_already_belongs_to_is_not_saved_again(site):
	site.db.exists.return_value = "row"

	module.claim_guest_orders()

	site.get_doc.assert_not_called()
	site.db.commit.assert_not_called()


@pytest.mark.parametrize("user", ["Guest", "Administrator", "abc@guest.invalid"])
def test_a_guest_the_administrator_and_a_shopper_link_nothing(site, user):
	site.session.user = user

	module.claim_guest_orders()

	site.get_all.assert_not_called()


def test_a_failure_is_logged_and_never_stops_the_sign_in(site):
	site.get_all.side_effect = RuntimeError("database gone")

	module.claim_guest_orders()

	site.log_error.assert_called_once()
