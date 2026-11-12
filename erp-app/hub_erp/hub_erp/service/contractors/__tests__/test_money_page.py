# License: MIT
"""Which addresses and which people the contractor money pages answer for. That Frappe asks this renderer before its own and
that the page then renders in the portal frame is checked on a test site (the release prod-copy test)."""

from importlib import import_module
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp import hooks
from hub_erp.service.contractors import money_page as module

PAGES = [
	"purchase-orders",
	"purchase-orders/PO-00031",
	"purchase-invoices",
	"purchase-invoices/PINV-00082",
]


@pytest.fixture
def site():
	"""A contractor user asking for an address. `site.at(path)` sets the address Frappe is resolving."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_contractor_user", return_value=True) as contractor,
	):
		frappe.local = SimpleNamespace(path="purchase-orders")
		yield SimpleNamespace(
			frappe=frappe, contractor=contractor, at=lambda path: setattr(frappe.local, "path", path)
		)


def renderer(endpoint="Purchase Order", status=None):
	"""What Frappe makes for each renderer: the endpoint its route rules gave (ERPNext's rule gives "Purchase Order" for the list
	and "order" for one record), not the address."""
	return module.ContractorMoneyPage(endpoint, status)


@pytest.mark.parametrize("path", PAGES)
def test_a_contractor_user_gets_the_pages_of_both_portal_rows_and_of_each_record_under_them(site, path):
	site.at(path)

	assert renderer().can_render() is True


@pytest.mark.parametrize(
	"path", ["purchase-orders-old", "purchase-invoicesx/1", "quotations", "orders", "me", "field-service"]
)
def test_it_leaves_every_other_address_to_frappe(site, path):
	site.at(path)

	assert renderer().can_render() is False
	site.contractor.assert_not_called()


def test_a_person_who_is_no_contractor_user_keeps_erpnexts_own_pages(site):
	"""A Supplier that is no contractor, a Customer and a guest: ERPNext's list and page answer as before."""
	site.contractor.return_value = False

	assert renderer().can_render() is False


def test_it_renders_the_money_page_as_the_address_the_person_asked_for(site):
	site.at("purchase-invoices/PINV-00082")

	assert renderer("order", 403).render() == "rendered purchase-invoices/PINV-00082 as 403"


def test_the_page_renderer_hook_names_a_renderer_frappe_will_load():
	"""Frappe skips a renderer whose path does not import or that has no `can_render` or `render`, and the person gets ERPNext's own
	page with nothing in the log but a line on the console."""
	(path,) = hooks.page_renderer
	module_name, _, class_name = path.rpartition(".")
	renderer_class = getattr(import_module(module_name), class_name)

	assert callable(renderer_class.can_render)
	assert callable(renderer_class.render)
