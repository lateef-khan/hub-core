# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import money_viewer
from hub_erp.www import contractor_money as page

NOT_FOR_YOU = "Purchase Orders and Purchase Invoices are for suppliers. Ask the office if you need access."


class NotPermitted(Exception):
	pass


def throw(message, exception):
	raise exception(message)


@pytest.fixture
def frappe():
	with (
		mock.patch.object(page, "frappe") as frappe,
		mock.patch.object(page, "_", side_effect=lambda text: text),
		mock.patch.object(page, "sees_the_rows", return_value=True),
		mock.patch.object(money_viewer, "_", side_effect=lambda text: text),
		mock.patch.object(page.money_page, "frappe", frappe),
	):
		frappe.PermissionError = NotPermitted
		frappe.throw.side_effect = throw
		frappe.session.user = "sam@acme.example"
		frappe.local = SimpleNamespace(path="purchase-orders")
		yield frappe


def test_a_person_who_is_shown_the_rows_gets_the_page_with_the_portals_side_menu_and_who_they_are(frappe):
	context = page.get_context(SimpleNamespace())

	assert context.contractor_money_boot == {"user": "sam@acme.example"}
	assert context.no_cache == 1
	# The portal's side menu (the Portal Settings rows) shows around the app.
	assert context.show_sidebar is True


@pytest.mark.parametrize(
	("path", "title"),
	[
		("purchase-orders", "Purchase Orders"),
		("purchase-orders/PO-00031", "Purchase Orders"),
		("purchase-invoices", "Purchase Invoices"),
		("purchase-invoices/PINV-00082", "Purchase Invoices"),
		("contractor_money", "Purchase Orders"),
	],
)
def test_the_title_is_the_portal_rows_name(frappe, path, title):
	frappe.local.path = path

	assert page.get_context(SimpleNamespace()).title == title


def test_a_person_who_is_shown_neither_row_who_opens_the_page_by_its_own_name_is_told_it_is_for_suppliers(
	frappe,
):
	page.sees_the_rows.return_value = False

	with pytest.raises(NotPermitted, match=NOT_FOR_YOU):
		page.get_context(SimpleNamespace())
