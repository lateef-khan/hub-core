# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.access import module_access as apply

# The modules.txt of frappe, erpnext, crm and a company app in the framework version 16.52.
SITE_MODULES = [
	*("Core", "Website", "Workflow", "Email", "Custom", "Geo", "Desk", "Integrations", "Printing"),
	*("Contacts", "Automation", "System", "Build", "Data", "Users"),
	*("Accounts", "CRM", "Buying", "Projects", "Selling", "Setup", "Manufacturing", "Stock", "Support"),
	*("Utilities", "Assets", "Portal", "Maintenance", "Regional", "ERPNext Integrations"),
	*("Quality Management", "Communication", "Telephony", "Bulk Transaction", "Subcontracting", "EDI"),
	*("FCRM", "Lead Syncing", "Acme Custom"),
]

ALWAYS_VISIBLE = ["Desk", "Contacts", "Communication", "Utilities"]
SYSTEM_ONLY = [
	*("Setup", "Core", "Users", "Custom", "Build", "Data", "Integrations", "Automation", "System"),
	*("Acme Custom", "Regional", "EDI", "Telephony", "Bulk Transaction"),
]
# A company's `hub_erp_module_access`, as `hook_map` reads it.
MODULE_MAP = {
	"All": ALWAYS_VISIBLE,
	"Sales User": ["Selling", "CRM", "FCRM"],
	"Sales Manager": ["Selling", "CRM", "FCRM"],
	"Purchase User": ["Buying", "Subcontracting"],
	"Purchase Manager": ["Buying", "Subcontracting"],
	"Stock User": ["Stock"],
	"Stock Manager": ["Stock"],
	"Item Manager": ["Stock"],
	"Manufacturing User": ["Manufacturing", "Subcontracting"],
	"Manufacturing Manager": ["Manufacturing", "Subcontracting"],
	"Accounts User": ["Accounts", "Assets"],
	"Accounts Manager": ["Accounts", "Assets"],
	"Projects User": ["Projects"],
	"Projects Manager": ["Projects"],
	"Support Team": ["Support"],
	"Maintenance User": ["Maintenance"],
	"Maintenance Manager": ["Maintenance"],
	"Quality Manager": ["Quality Management"],
	"Website Manager": ["Website"],
	"Acme-Staff": [],
	"System Manager": SYSTEM_ONLY,
}


def _visible(roles):
	return sorted(set(SITE_MODULES) - set(apply.blocked_modules(roles, SITE_MODULES, MODULE_MAP)))


def test_a_user_with_no_role_sees_only_the_modules_of_every_user():
	assert _visible([]) == sorted(ALWAYS_VISIBLE)


def test_a_user_sees_the_union_of_the_modules_of_all_their_roles():
	assert _visible(["Sales User", "Purchase Manager", "Stock User"]) == sorted(
		[*ALWAYS_VISIBLE, "Selling", "CRM", "FCRM", "Buying", "Subcontracting", "Stock"]
	)


def test_a_module_two_roles_share_is_visible_once():
	assert _visible(["Purchase User", "Manufacturing User"]) == sorted(
		[*ALWAYS_VISIBLE, "Buying", "Subcontracting", "Manufacturing"]
	)


def test_system_manager_sees_every_module():
	assert apply.blocked_modules(["System Manager", "Sales User"], SITE_MODULES, MODULE_MAP) == []


@pytest.mark.parametrize("module", sorted(SYSTEM_ONLY))
def test_a_module_listed_under_system_manager_is_blocked_for_everyone_else(module):
	roles = ["Sales Manager", "Accounts Manager", "Stock Manager", "Website Manager", "Support Team"]
	assert module in apply.blocked_modules(roles, SITE_MODULES, MODULE_MAP)


def test_a_module_no_rule_names_is_blocked_even_when_the_site_adds_it():
	assert "Brand New Module" in apply.blocked_modules(
		["Sales Manager"], [*SITE_MODULES, "Brand New Module"], MODULE_MAP
	)


def test_a_module_the_site_does_not_have_is_not_blocked():
	site = [module for module in SITE_MODULES if module != "EDI"]
	assert apply.blocked_modules([], site, MODULE_MAP) == sorted(set(site) - set(ALWAYS_VISIBLE))


def test_the_modules_no_rule_names_are_reported():
	assert apply.unmapped_modules([*SITE_MODULES, "Brand New Module"], MODULE_MAP) == [
		"Brand New Module",
		"ERPNext Integrations",
		"Email",
		"Geo",
		"Lead Syncing",
		"Portal",
		"Printing",
		"Workflow",
	]


def test_a_role_with_an_empty_list_adds_no_module():
	assert apply.blocked_modules(["Acme-Staff"], SITE_MODULES, MODULE_MAP) == apply.blocked_modules(
		[], SITE_MODULES, MODULE_MAP
	)


def test_a_role_with_no_rule_adds_no_module():
	assert apply.blocked_modules(
		["Desk User", "Employee"], SITE_MODULES, MODULE_MAP
	) == apply.blocked_modules([], SITE_MODULES, MODULE_MAP)


class FakeUser:
	"""Just enough of a User: roles, block_modules, set and save (a save runs the validate hook)."""

	def __init__(self, name, roles, blocked=()):
		self.name = name
		self.roles = [SimpleNamespace(role=role) for role in roles]
		self.block_modules = [SimpleNamespace(module=module) for module in blocked]
		self.saves = 0

	def set(self, field, rows):
		setattr(self, field, [SimpleNamespace(**row) for row in rows])

	def save(self, **_kwargs):
		self.saves += 1
		apply.set_blocked_modules(self)


@pytest.fixture
def company_map():
	"""The company app's `hub_erp_module_access`. A test empties it for a company that sets none."""
	with mock.patch.object(apply, "hook_map", return_value=MODULE_MAP) as hook_map:
		yield hook_map


@pytest.fixture(autouse=True)
def site(company_map):
	with (
		mock.patch.object(apply, "frappe") as frappe,
		mock.patch.object(apply, "get_blockable_module_names", return_value=SITE_MODULES),
	):
		yield frappe


def _blocked(user):
	return sorted(row.module for row in user.block_modules)


def test_the_map_is_the_company_apps_hook_key(company_map):
	assert apply.module_map() == MODULE_MAP
	company_map.assert_called_once_with("hub_erp_module_access")


def test_saving_a_user_sets_the_blocked_modules_from_their_roles():
	user = FakeUser("ana@example.com", ["Stock User"])
	assert apply.set_blocked_modules(user) is True
	assert _blocked(user) == apply.blocked_modules(["Stock User"], SITE_MODULES, MODULE_MAP)


def test_a_new_role_changes_the_blocked_modules_on_the_next_save():
	"""A Role Profile edit adds a role to every user on it; the framework then saves each user."""
	user = FakeUser("ana@example.com", ["Stock User"])
	apply.set_blocked_modules(user)
	user.roles.append(SimpleNamespace(role="Sales User"))
	user.save()
	assert "Selling" not in _blocked(user)
	assert "Stock" not in _blocked(user)


def test_the_map_wins_over_the_rows_of_a_module_profile():
	user = FakeUser("ana@example.com", ["Sales User"], blocked=["Selling", "Stock"])
	apply.set_blocked_modules(user)
	assert "Selling" not in _blocked(user)
	assert "Stock" in _blocked(user)


@pytest.mark.parametrize("name", ["Administrator", "Guest"])
def test_administrator_and_guest_are_left_alone(name):
	user = FakeUser(name, [])
	assert apply.set_blocked_modules(user) is False
	assert user.block_modules == []


def test_with_no_map_a_users_rows_are_left_as_they_are(company_map):
	company_map.return_value = {}
	user = FakeUser("ana@example.com", ["Sales User"], blocked=["Selling", "Stock"])
	assert apply.set_blocked_modules(user) is False
	assert _blocked(user) == ["Selling", "Stock"]


def test_with_no_map_setup_reads_no_user(site, company_map):
	company_map.return_value = {}
	assert apply.apply_to_all_users() == []
	site.get_all.assert_not_called()


def test_setup_saves_only_the_users_whose_modules_change(site):
	right = FakeUser("right@example.com", ["Stock User"])
	apply.set_blocked_modules(right)
	wrong = FakeUser("wrong@example.com", ["Sales User"])
	users = {user.name: user for user in (right, wrong)}
	site.get_all.return_value = list(users)
	site.get_doc.side_effect = lambda _doctype, name: users[name]

	assert apply.apply_to_all_users() == ["wrong@example.com"]
	assert (right.saves, wrong.saves) == (0, 1)


def test_setup_run_a_second_time_saves_nobody(site):
	users = {name: FakeUser(name, roles) for name, roles in (("a@x.com", ["Stock User"]), ("b@x.com", []))}
	site.get_all.return_value = list(users)
	site.get_doc.side_effect = lambda _doctype, name: users[name]

	assert apply.apply_to_all_users() == ["a@x.com", "b@x.com"]
	assert apply.apply_to_all_users() == []
	assert [user.saves for user in users.values()] == [1, 1]


def test_setup_reads_only_enabled_users_and_not_administrator_or_guest(site):
	site.get_all.return_value = []
	apply.apply_to_all_users()
	site.get_all.assert_called_once_with(
		"User", filters={"enabled": 1, "name": ["not in", ("Administrator", "Guest")]}, pluck="name"
	)
