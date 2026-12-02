# License: MIT
"""Which addresses and which people the money pages answer for. That the framework asks this renderer before its own and
that the page then renders in the portal frame is checked on a test site (the release prod-copy test)."""

from importlib import import_module
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp import hooks
from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.service.contractors import money_page as module
from hub_erp.service.contractors import money_viewer

PAGES = [
	"purchase-orders",
	"purchase-orders/PO-00031",
	"purchase-invoices",
	"purchase-invoices/PINV-00082",
]


@pytest.fixture
def site():
	"""A Supplier user asking for an address. `site.at(path)` sets the address the framework is resolving."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(money_viewer, "frappe") as session,
		mock.patch.object(choices, "frappe") as roles,
		mock.patch.object(choices, "hook_functions", return_value=[]) as company_rows,
	):
		frappe.local = SimpleNamespace(path="purchase-orders")
		session.session.user = "sam@acme.example"
		roles.local = mock.Mock(**{choices.REQUEST_KEY: None})
		roles.get_roles.return_value = ["Supplier"]
		yield SimpleNamespace(
			session=session,
			roles=roles,
			company_rows=company_rows,
			at=lambda path: setattr(frappe.local, "path", path),
		)


def renderer(endpoint="Purchase Order", status=None):
	"""What the framework makes for each renderer: the endpoint its route rules gave (the ERP's rule gives "Purchase Order" for the list
	and "order" for one record), not the address."""
	return module.ContractorMoneyPage(endpoint, status)


@pytest.mark.parametrize("path", PAGES)
def test_a_supplier_user_gets_the_pages_of_both_portal_rows_and_of_each_record_under_them(site, path):
	"""The ERP shows its two rows to the Supplier role, contractor or not."""
	site.at(path)

	assert renderer().can_render() is True


@pytest.mark.parametrize(
	"path", ["purchase-orders-old", "purchase-invoicesx/1", "quotations", "orders", "me", "field-service"]
)
def test_it_leaves_every_other_address_to_frappe(site, path):
	site.at(path)

	assert renderer().can_render() is False
	site.roles.get_roles.assert_not_called()


def test_a_person_who_is_shown_neither_row_keeps_erpnexts_own_pages(site):
	site.roles.get_roles.return_value = ["Customer"]

	assert renderer().can_render() is False


def test_a_company_apps_role_for_the_portal_rows_decides_who_gets_the_pages(site):
	"""A company whose portal rows use another role replaces the `supplier_money` row of the role table."""
	site.company_rows.return_value = [lambda: [RoleChoice("supplier_money", ("Acme Vendor",))]]
	site.roles.get_roles.return_value = ["Supplier"]

	assert renderer().can_render() is False

	site.roles.get_roles.return_value = ["Acme Vendor"]
	choices.frappe.local = mock.Mock(**{choices.REQUEST_KEY: None})

	assert renderer().can_render() is True


def test_a_guest_keeps_erpnexts_own_sign_in(site):
	site.session.session.user = "Guest"
	site.roles.get_roles.return_value = ["Supplier", "Guest"]

	assert renderer().can_render() is False


def test_it_renders_the_money_page_as_the_address_the_person_asked_for(site):
	site.at("purchase-invoices/PINV-00082")

	assert renderer("order", 403).render() == "rendered purchase-invoices/PINV-00082 as 403"


@pytest.mark.parametrize("path", hooks.page_renderer)
def test_the_page_renderer_hook_names_a_renderer_frappe_will_load(path):
	"""The framework skips a renderer whose path does not import or that has no `can_render` or `render`, and the person gets the ERP's own
	page with nothing in the log but a line on the console."""
	module_name, _, class_name = path.rpartition(".")
	renderer_class = getattr(import_module(module_name), class_name)

	assert callable(renderer_class.can_render)
	assert callable(renderer_class.render)
