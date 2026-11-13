# License: MIT
"""The table of the roles each Hub Core screen or action uses, and how a company app replaces a row (docs/access.md)."""

from unittest import mock

import pytest

from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.shared.types.setup_error import SetupError

# The role names Hub Core's code used before the table, on main 0c92d182: a site with no company row keeps them.
TODAYS_ROLES = {
	"service_desk": ("Support Team", "Maintenance User"),
	"service_desk_home": ("Support Team",),
	"claim_reviewers": ("Maintenance User", "Support Team"),
	"visit_reviewers": ("Projects User",),
	"override_readers": ("Maintenance User",),
	"warranty_approver": ("Maintenance Manager",),
	"draft_po_recipients": ("Purchase User",),
	"outage_alerts": ("System Manager",),
	"field_service": ("Projects User",),
	"supplier_money": ("Supplier",),
}


def _company_apps(*apps):
	"""The company apps' `hub_erp_role_choices` functions, in install order: each returns its app's rows."""
	return mock.patch.object(
		choices, "hook_functions", return_value=[lambda rows=rows: rows for rows in apps]
	)


def test_a_site_with_no_company_row_keeps_the_roles_hub_core_used_before_the_table():
	with _company_apps() as hooks:
		found = {key: row.roles for key, row in choices.choices().items()}

	hooks.assert_called_once_with("hub_erp_role_choices")
	assert found == TODAYS_ROLES


def test_a_company_row_replaces_hub_cores_row_and_leaves_the_others():
	with _company_apps([RoleChoice("field_service", ("Acme Field Service",))]):
		assert choices.roles_for("field_service") == ("Acme Field Service",)
		assert choices.roles_for("service_desk") == ("Support Team", "Maintenance User")


def test_the_last_installed_apps_row_wins():
	first = [RoleChoice("outage_alerts", ("Acme Admin",)), RoleChoice("visit_reviewers", ("Acme Dispatch",))]
	last = [RoleChoice("outage_alerts", ("Acme IT",))]
	with _company_apps(first, last):
		assert choices.roles_for("outage_alerts") == ("Acme IT",)
		assert choices.roles_for("visit_reviewers") == ("Acme Dispatch",)


@pytest.mark.parametrize(
	("row", "message"),
	[
		pytest.param(
			RoleChoice("feild_service", ("Acme Field Service",)),
			"hub_erp_role_choices names feild_service, which is no Hub Core role choice.",
			id="a key Hub Core does not know",
		),
		pytest.param(
			RoleChoice("field_service", ()),
			"hub_erp_role_choices gives field_service no role.",
			id="a row with no role",
		),
		pytest.param(
			RoleChoice("warranty_approver", ("Service Lead", "Maintenance Manager")),
			"hub_erp_role_choices gives warranty_approver 2 roles; it takes one.",
			id="two roles for a one-role row",
		),
	],
)
def test_a_wrong_company_row_stops_and_says_what_to_change(row, message):
	with _company_apps([row]), pytest.raises(SetupError, match=message):
		choices.choices()


@pytest.mark.parametrize(
	("roles", "holds"),
	[
		pytest.param(["Projects User", "Stock User"], True, id="one of the row's roles"),
		pytest.param(["Projects Manager"], False, id="none of them"),
	],
)
def test_a_person_holds_a_row_when_they_have_one_of_its_roles(roles, holds):
	with _company_apps(), mock.patch.object(choices, "frappe") as frappe:
		frappe.local = mock.Mock(**{choices.REQUEST_KEY: None})
		frappe.get_roles.return_value = roles

		assert choices.holds("field_service", "dan@example.com") is holds

	frappe.get_roles.assert_called_once_with("dan@example.com")


def test_a_request_gathers_the_company_apps_rows_once():
	with _company_apps([RoleChoice("field_service", ("Acme Field Service",))]) as hooks:
		choices.roles_for("service_desk")
		choices.roles_for("outage_alerts")

		assert choices.roles_for("field_service") == ("Acme Field Service",)

	hooks.assert_called_once_with("hub_erp_role_choices")
