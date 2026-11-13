# License: MIT
"""The rights on a claim's Coverage Override (the design's choice D1 and its follow-up): the approver role, default
Maintenance Manager, reads and writes the override; Maintenance User and the AI agent read it. Each is given once."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.access import choices
from hub_erp.access.types.role_choice import RoleChoice
from hub_erp.service import override_rights as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "settings") as settings,
		mock.patch.object(module, "grant") as grant,
	):
		frappe.db.exists.return_value = True
		frappe.db.get_default.return_value = None
		settings.approver_role.return_value = "Maintenance Manager"
		yield SimpleNamespace(frappe=frappe, settings=settings, grant=grant)


def test_the_first_run_gives_the_readers_read_and_the_approver_read_and_write(site):
	assert module.apply_override_rights() == ["Maintenance User", "Hub Agent", "Maintenance Manager"]
	assert [call.args for call in site.grant.call_args_list] == [
		("Maintenance User", ("read",)),
		("Hub Agent", ("read",)),
		("Maintenance Manager", ("read", "write")),
	]
	site.frappe.db.set_default.assert_called_once_with(
		module.GRANTED, "Hub Agent:read\nMaintenance Manager:read+write\nMaintenance User:read"
	)


def test_a_right_given_before_is_not_given_again(site):
	site.frappe.db.get_default.return_value = (
		"Hub Agent:read\nMaintenance Manager:read+write\nMaintenance User:read"
	)
	assert module.apply_override_rights() == []
	site.grant.assert_not_called()


def test_a_new_approver_role_gets_its_rights_once(site):
	site.frappe.db.get_default.return_value = (
		"Hub Agent:read\nMaintenance Manager:read+write\nMaintenance User:read"
	)
	site.settings.approver_role.return_value = "Quality Manager"
	assert module.apply_override_rights() == ["Quality Manager"]
	site.grant.assert_called_once_with("Quality Manager", ("read", "write"))


def test_a_reader_named_as_approver_also_gets_write(site):
	site.frappe.db.get_default.return_value = "Hub Agent:read\nMaintenance User:read"
	site.settings.approver_role.return_value = "Maintenance User"
	assert module.apply_override_rights() == ["Maintenance User"]
	site.grant.assert_called_once_with("Maintenance User", ("read", "write"))


def test_a_role_the_site_lacks_waits_for_a_later_run(site):
	site.frappe.db.exists.side_effect = lambda doctype, name=None: doctype == "DocType" or name != "Hub Agent"
	assert module.apply_override_rights() == ["Maintenance User", "Maintenance Manager"]
	site.frappe.db.set_default.assert_called_once_with(
		module.GRANTED, "Maintenance Manager:read+write\nMaintenance User:read"
	)


def test_the_company_apps_readers_read_the_override_with_the_agent(site):
	row = RoleChoice("override_readers", ("Service Agent", "Dispatcher"))
	with mock.patch.object(choices, "hook_functions", return_value=[lambda: [row]]):
		assert module.apply_override_rights() == [
			"Service Agent",
			"Dispatcher",
			"Hub Agent",
			"Maintenance Manager",
		]

	assert site.grant.call_args_list[:3] == [
		mock.call("Service Agent", ("read",)),
		mock.call("Dispatcher", ("read",)),
		mock.call("Hub Agent", ("read",)),
	]
