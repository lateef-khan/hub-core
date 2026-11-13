# License: MIT

from unittest import mock

import pytest

from hub_erp.service.desk import apply as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_workspace_and_cards", return_value=["Workspace Service Desk"]) as ws,
		mock.patch.object(module, "desk_roles", return_value=["Support Team"]) as roles,
		mock.patch.object(module, "apply_document_links", return_value=["Customer: Serial No"]),
		mock.patch.object(module, "apply_search", return_value=["RMA"]),
		mock.patch.object(module, "apply_serial_search", return_value=True),
		mock.patch.object(module, "apply_full_issue_form", return_value=True),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		frappe.db.get_default.return_value = None
		frappe.flags.in_install = False
		yield mock.Mock(frappe=frappe, workspace=ws, roles=roles)


def test_the_first_run_makes_the_workspace_the_links_and_the_search(site):
	assert module.apply_service_desk() == [
		"Workspace Service Desk",
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Issue full form",
	]
	site.frappe.db.set_default.assert_called_once_with(module.MADE, "1")


def test_the_workspace_is_not_made_again_but_the_links_are_kept(site):
	site.frappe.db.get_default.return_value = "1"

	assert module.apply_service_desk() == [
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Issue full form",
	]
	site.workspace.assert_not_called()
	site.frappe.db.set_default.assert_not_called()


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]

	assert module.apply_service_desk() == []
	site.workspace.assert_not_called()


def test_the_workspace_waits_while_hub_erp_installs(site):
	site.frappe.flags.in_install = "hub_erp"

	assert module.apply_service_desk() == [
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Issue full form",
	]
	site.workspace.assert_not_called()
	site.frappe.db.set_default.assert_not_called()


def test_the_workspace_waits_while_the_site_has_none_of_its_roles(site):
	site.roles.return_value = []

	module.apply_service_desk()

	site.workspace.assert_not_called()
	site.frappe.db.set_default.assert_not_called()
