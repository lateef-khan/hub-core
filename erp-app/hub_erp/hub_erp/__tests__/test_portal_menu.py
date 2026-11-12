# License: MIT
"""The "Field Service" row of ERPNext's portal menu (the sidebar of `/portal`) shows to the people who use the page, and the
app drawer's Portal tile shows to the same people, so a person with the tile always finds the row."""

from unittest import mock

import pytest

from hub_erp import hooks
from hub_erp.service import field_service
from hub_erp.service.desk import role_profile

FIELD_SERVICE_ROUTE = "/field-service"

HOOKS = {
	"standard_portal_menu_items": hooks.standard_portal_menu_items,
	"portal_menu_items": getattr(hooks, "portal_menu_items", []),
}


def _menu_for(roles):
	"""The rows Frappe 16's `get_portal_sidebar_items` (frappe/website/utils.py) gives a person with these roles: the Portal
	Settings menu, which `sync_menu` fills from `standard_portal_menu_items` on migrate, then the `portal_menu_items` hook.
	A row with a role is for the people who have that role; a row with none is for everyone."""
	rows = [*HOOKS["standard_portal_menu_items"], *HOOKS["portal_menu_items"]]

	return [row for row in rows if not row.get("role") or row["role"] in roles]


class Context(dict):
	"""The website context as the hook reads it: `context.sidebar_items` and `context.get("sidebar_items")`."""

	__getattr__ = dict.get

	def __setattr__(self, name, value):
		self[name] = value


def _field_service_rows(roles):
	"""The rows the sidebar of a portal page shows: Frappe builds the menu from the roles, then runs the `update_website_context`
	hooks on the page's context (frappe/website/page_renderers/base_template_page.py), which is where the page gets its final say."""
	context = Context(sidebar_items=_menu_for(roles))
	field_service.update_website_context(context)

	return [row for row in context.sidebar_items if row["route"] == FIELD_SERVICE_ROUTE]


def _tile_shows_for(roles):
	with mock.patch.object(field_service, "frappe") as frappe:
		frappe.get_hooks.side_effect = lambda name: HOOKS.get(name, [])
		frappe.get_roles.return_value = list(roles)

		return field_service.has_app_permission()


@pytest.mark.parametrize(
	"roles",
	[
		pytest.param(role_profile.TECHNICIAN_ROLES, id="a technician"),
		# ERPNext gives a portal user of a Supplier the role Supplier (erpnext/portal/utils.py).
		pytest.param(("Supplier",), id="a contractor user"),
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


def test_the_hook_leaves_every_other_row_as_it_was():
	other = {"title": "Orders", "route": "/orders", "role": "Customer"}
	context = Context(sidebar_items=[other, *_menu_for(("Supplier", *role_profile.TECHNICIAN_ROLES)), other])
	field_service.update_website_context(context)

	assert context.sidebar_items.count(other) == 2
	assert [row["title"] for row in context.sidebar_items].count("Field Service") == 1


def test_the_hook_leaves_a_page_with_no_sidebar_alone():
	context = Context()
	field_service.update_website_context(context)

	assert context.get("sidebar_items") is None
