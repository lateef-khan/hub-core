# License: MIT
"""The "Field Service" row of the ERP's portal menu (the sidebar of `/portal`) shows to the people who use the page, and the
app drawer's Portal tile shows to the same people, so a person with the tile always finds the row. A technician is a person
with a role of the table's `field_service` row (docs/erp-app/access/table.md); a contractor user has the role Supplier."""

import importlib
from unittest import mock

import pytest

from hub_erp import hooks
from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.navigation import portal_menu
from hub_erp.service import field_service

FIELD_SERVICE_ROUTE = "/field-service"
# What a person needs for the page: Projects User works Tasks, Maintenance User reads the Warranty Claim, Stock User the Serial No.
TECHNICIAN_ROLES = ("Maintenance User", "Projects User", "Stock User")

HOOKS = {
	"standard_portal_menu_items": hooks.standard_portal_menu_items,
	"portal_menu_items": getattr(hooks, "portal_menu_items", []),
}


def _menu_for(roles):
	"""The rows `get_portal_sidebar_items` of the framework version 16 (frappe/website/utils.py) gives a person with these roles: the Portal
	Settings menu, which `sync_menu` fills from `standard_portal_menu_items` on migrate, then the `portal_menu_items` hook.
	A row with a role is for the people who have that role; a row with none is for everyone."""
	rows = [*HOOKS["standard_portal_menu_items"], *HOOKS["portal_menu_items"]]

	return [row for row in rows if not row.get("role") or row["role"] in roles]


class Context(dict):
	"""The website context as the hook reads it: `context.sidebar_items` and `context.get("sidebar_items")`."""

	__getattr__ = dict.get

	def __setattr__(self, name, value):
		self[name] = value


def _signed_in(roles, company_rows=()):
	"""The signed-in person has these roles, and the company app hands in these role choices."""
	return mock.patch.multiple(
		choices,
		hook_functions=mock.Mock(return_value=[lambda: list(company_rows)]),
		frappe=mock.Mock(
			local=mock.Mock(**{choices.REQUEST_KEY: None}), get_roles=mock.Mock(return_value=list(roles))
		),
	)


def _run_website_hooks(context):
	"""The framework builds the menu from the roles, then runs the `update_website_context` hooks on the page's context in their
	order in hooks.py (frappe/website/page_renderers/base_template_page.py), which is where the page gets its final say.
	The map tiles' hook writes the page's boot, which this context has not got."""
	for path in hooks.update_website_context:
		module, _, name = path.rpartition(".")
		if module != "hub_erp.maps.tiles":
			getattr(importlib.import_module(module), name)(context)


def _field_service_rows(roles, company_rows=()):
	context = Context(sidebar_items=_menu_for(roles))
	with _signed_in(roles, company_rows):
		_run_website_hooks(context)

	return [row for row in context.sidebar_items if row["route"] == FIELD_SERVICE_ROUTE]


def _tile_shows_for(roles, company_rows=()):
	with _signed_in(roles, company_rows), mock.patch.object(field_service, "frappe") as frappe:
		frappe.get_hooks.side_effect = lambda name: HOOKS.get(name, [])
		frappe.get_roles.return_value = list(roles)

		return field_service.has_app_permission()


@pytest.mark.parametrize(
	"roles",
	[
		pytest.param(TECHNICIAN_ROLES, id="a technician"),
		# The ERP gives a portal user of a Supplier the role Supplier (erpnext/portal/utils.py).
		pytest.param(("Supplier",), id="a contractor user"),
		pytest.param((*TECHNICIAN_ROLES, "Supplier"), id="a technician who is also a contractor user"),
	],
)
def test_the_portal_menu_has_one_field_service_row_for_those_who_use_the_page(roles):
	rows = _field_service_rows(roles)

	assert [row["title"] for row in rows] == ["Field Service"]
	assert _tile_shows_for(roles) is True


@pytest.mark.parametrize(
	"roles",
	[
		pytest.param(("Customer",), id="a customer"),
		# Projects Manager reads a Task, but no Field Service row is for that role.
		pytest.param(("Projects Manager",), id="a projects manager without Projects User"),
		pytest.param(("Guest",), id="a guest"),
	],
)
def test_neither_the_row_nor_the_tile_shows_to_anyone_else(roles):
	assert _field_service_rows(roles) == []
	assert _tile_shows_for(roles) is False


def test_a_company_apps_field_service_role_gets_the_row_and_the_tile_in_place_of_projects_user():
	row = RoleChoice("field_service", ("Acme Field Service",))

	assert [r["title"] for r in _field_service_rows(("Acme Field Service",), [row])] == ["Field Service"]
	assert _tile_shows_for(("Acme Field Service",), [row]) is True
	assert _field_service_rows(TECHNICIAN_ROLES, [row]) == []
	assert _tile_shows_for(TECHNICIAN_ROLES, [row]) is False


def test_a_technicians_row_comes_after_their_other_rows_and_frappes_cached_menu_is_left_as_it_was():
	orders = {"title": "Orders", "route": "/orders"}
	cached = [orders]
	context = Context(sidebar_items=cached)
	with _signed_in(TECHNICIAN_ROLES):
		field_service.add_field_service_row(context)

	assert [row["title"] for row in context.sidebar_items] == ["Orders", "Field Service"]
	assert cached == [orders]


@pytest.mark.parametrize(
	"context",
	[
		pytest.param(Context(), id="a page with no sidebar"),
		pytest.param(
			Context(website_sidebar="Help", sidebar_items=[{"title": "FAQ", "route": "/faq"}]),
			id="a page with a Website Sidebar of its own",
		),
	],
)
def test_a_page_whose_sidebar_is_not_the_portal_menu_gets_no_row(context):
	before = dict(context)
	with _signed_in(TECHNICIAN_ROLES):
		field_service.add_field_service_row(context)

	assert context == before


def test_the_hook_keeps_the_first_row_of_every_repeated_route_and_leaves_the_rest_in_order():
	orders = {"title": "Orders", "route": "/orders", "role": "Customer"}
	invoices = {"title": "Invoices", "route": "/invoices"}
	orders_again = {"title": "My orders", "route": "/orders", "role": "Supplier"}
	invoices_again = {"title": "Bills", "route": "/invoices"}
	addresses = {"title": "Addresses", "route": "/addresses"}
	context = Context(sidebar_items=[orders, invoices, orders_again, addresses, invoices_again])
	portal_menu.update_website_context(context)

	assert context.sidebar_items == [orders, invoices, addresses]


def test_the_hook_keeps_every_row_with_no_route():
	heading = {"title": "Account"}
	other_heading = {"title": "Help"}
	context = Context(sidebar_items=[heading, other_heading])
	portal_menu.update_website_context(context)

	assert context.sidebar_items == [heading, other_heading]


def test_the_hook_leaves_a_page_with_no_sidebar_alone():
	context = Context()
	portal_menu.update_website_context(context)

	assert context.get("sidebar_items") is None
