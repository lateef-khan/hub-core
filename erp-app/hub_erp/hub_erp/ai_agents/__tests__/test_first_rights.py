# License: MIT
"""A company app names the first rights of an agent's new role; each is written once, so an admin's change lasts."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import first_rights
from hub_erp.ai_agents.types.agent_entry import AgentEntry
from hub_erp.ai_agents.types.listed_agent import ListedAgent
from hub_erp.shared.types.setup_error import SetupError


def _serial_rights():
	return {"guest": {"Spoken Serial": ["read"]}, "mail-drafter": {"Spoken Serial": ["read"]}}


def _mail_rights():
	return {"mail-drafter": {"Contact": ["read"], "Customer": ["read"]}}


@pytest.fixture
def site():
	"""A site with these DocTypes, its site defaults in memory; `site.grant` records each grant made,
	`site.hook_functions` gives the company apps' rights functions."""
	defaults = {}
	with (
		mock.patch.object(first_rights, "frappe") as frappe,
		mock.patch.object(first_rights, "grant") as grant,
		mock.patch.object(
			first_rights, "hook_functions", return_value=[_serial_rights, _mail_rights]
		) as hook_functions,
	):
		frappe.db.exists.side_effect = lambda doctype, name: (
			name in {"Spoken Serial", "Contact", "Customer", "Delivery Note"}
			if doctype == "DocType"
			else name == {"doc_type": "Delivery Note", "perm_type": "tracking_lookup"}
		)
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		yield SimpleNamespace(db=frappe.db, grant=grant, hook_functions=hook_functions)


def _grants(site):
	return sorted(call.args for call in site.grant.call_args_list)


def test_each_right_the_company_apps_name_is_given_to_the_agents_role(site):
	rights = first_rights.load_first_rights([])

	first_rights.grant_first_rights(rights, ["guest", "mail-drafter"])

	assert _grants(site) == [
		("Contact", "Hub AI mail-drafter", 0, ["read"]),
		("Customer", "Hub AI mail-drafter", 0, ["read"]),
		("Spoken Serial", "Hub AI guest", 0, ["read"]),
		("Spoken Serial", "Hub AI mail-drafter", 0, ["read"]),
	]


def test_a_right_given_once_is_not_given_again_so_an_admin_who_took_it_away_keeps_it_away(site):
	rights = first_rights.load_first_rights([])
	first_rights.grant_first_rights(rights, ["guest", "mail-drafter"])
	site.grant.reset_mock()

	changed = first_rights.grant_first_rights(rights, ["guest", "mail-drafter"])

	assert changed == []
	site.grant.assert_not_called()


def test_a_right_for_an_agent_the_file_does_not_list_is_not_given(site):
	first_rights.grant_first_rights(first_rights.load_first_rights([]), ["guest"])

	assert _grants(site) == [("Spoken Serial", "Hub AI guest", 0, ["read"])]


def test_a_right_on_a_doctype_the_site_lacks_is_given_on_a_later_run_once_it_is_there(site):
	rights = first_rights.load_first_rights([])
	site.db.exists.side_effect = lambda doctype, name: name in {"Contact", "Customer"}
	first_rights.grant_first_rights(rights, ["guest"])
	site.db.exists.side_effect = lambda doctype, name: True

	first_rights.grant_first_rights(rights, ["guest"])

	assert _grants(site) == [("Spoken Serial", "Hub AI guest", 0, ["read"])]


def test_a_right_frappe_does_not_have_stops_setup_before_any_change(site):
	site.hook_functions.return_value = [lambda: {"guest": {"Spoken Serial": ["read", "peek"]}}]

	with pytest.raises(SetupError, match="peek"):
		first_rights.load_first_rights([])


def _listed(rights):
	return [
		ListedAgent(
			"acme_custom",
			AgentEntry(name="drafter", module="acme_custom.agents.drafter", kind="workflow", rights=rights),
		)
	]


def test_the_rights_of_an_entry_of_hub_erp_agents_standard_or_custom_are_given_to_its_role(site):
	site.hook_functions.return_value = []
	rights = first_rights.load_first_rights(
		_listed({"Customer": ["read"], "Delivery Note": ["tracking_lookup"]})
	)

	first_rights.grant_first_rights(rights, ["drafter"])

	assert _grants(site) == [
		("Customer", "Hub AI drafter", 0, ["read"]),
		("Delivery Note", "Hub AI drafter", 0, ["tracking_lookup"]),
	]


def test_a_custom_right_the_doctype_has_no_permission_type_for_stops_setup_before_any_change(site):
	with pytest.raises(SetupError, match="dealer_check on Customer, which is neither a standard right"):
		first_rights.load_first_rights(_listed({"Customer": ["dealer_check"]}))

	site.grant.assert_not_called()
