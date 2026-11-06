# License: MIT
"""The "Field Service" row of ERPNext's portal menu (the sidebar of `/portal`) shows to the people who use the page."""

import pytest

from hub_erp import hooks
from hub_erp.service.desk import role_profile

FIELD_SERVICE_ROUTE = "/field-service"


def _menu_for(roles):
	"""The rows Frappe 16's `get_portal_sidebar_items` (frappe/website/utils.py) gives a person with these roles: the Portal
	Settings menu, which `sync_menu` fills from `standard_portal_menu_items` on migrate, then the `portal_menu_items` hook.
	A row with a role is for the people who have that role; a row with none is for everyone."""
	rows = [*hooks.standard_portal_menu_items, *getattr(hooks, "portal_menu_items", [])]

	return [row for row in rows if not row.get("role") or row["role"] in roles]


def _field_service_rows(roles):
	return [row for row in _menu_for(roles) if row["route"] == FIELD_SERVICE_ROUTE]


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


def test_the_portal_menu_has_no_field_service_row_for_a_customer():
	assert _field_service_rows(("Customer",)) == []
