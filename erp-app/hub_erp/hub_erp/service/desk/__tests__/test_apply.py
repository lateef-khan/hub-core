# License: MIT

from unittest import mock

import pytest

from hub_erp.service.desk import apply as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_workspace_and_cards", return_value=["Workspace Service Desk"]) as ws,
		mock.patch.object(module, "make_role_profile", return_value=True) as profile,
		mock.patch.object(module, "make_technician_profile", return_value=True) as technician,
		mock.patch.object(module, "make_service_manager_profile", return_value=True) as manager,
		mock.patch.object(module, "apply_document_links", return_value=["Customer: Serial No"]),
		mock.patch.object(module, "apply_search", return_value=["RMA"]),
		mock.patch.object(module, "apply_serial_search", return_value=True),
		mock.patch.object(module, "apply_support_team_rights", return_value=["Serial No"]),
		mock.patch.object(module, "apply_full_issue_form", return_value=True),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		frappe.db.get_default.return_value = None
		yield mock.Mock(frappe=frappe, workspace=ws, profile=profile, technician=technician, manager=manager)


def test_the_first_run_makes_the_workspace_the_profile_the_links_and_the_search(site):
	assert module.apply_service_desk() == [
		"Workspace Service Desk",
		"Role Profile Service Agent",
		"Role Profile Technician",
		"Role Profile Service Manager",
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Support Team rights on Serial No",
		"Issue full form",
	]
	assert [call.args for call in site.frappe.db.set_default.call_args_list] == [
		(module.MADE, "1"),
		(module.TECHNICIAN_MADE, "1"),
		(module.SERVICE_MANAGER_MADE, "1"),
	]


def test_the_workspace_and_the_profiles_are_not_made_again_but_the_links_are_kept(site):
	site.frappe.db.get_default.return_value = "1"

	assert module.apply_service_desk() == [
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Support Team rights on Serial No",
		"Issue full form",
	]
	site.workspace.assert_not_called()
	site.profile.assert_not_called()
	site.technician.assert_not_called()
	site.manager.assert_not_called()


def test_a_site_that_made_the_workspace_before_the_technician_profile_existed_gets_the_profile_once(site):
	site.frappe.db.get_default.side_effect = lambda key: "1" if key != module.TECHNICIAN_MADE else None

	assert module.apply_service_desk() == [
		"Role Profile Technician",
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Support Team rights on Serial No",
		"Issue full form",
	]
	site.workspace.assert_not_called()
	site.frappe.db.set_default.assert_called_once_with(module.TECHNICIAN_MADE, "1")


def test_a_site_that_made_the_other_profiles_before_the_service_manager_existed_gets_it_once(site):
	site.frappe.db.get_default.side_effect = lambda key: "1" if key != module.SERVICE_MANAGER_MADE else None

	assert module.apply_service_desk() == [
		"Role Profile Service Manager",
		"Document Link Customer: Serial No",
		"search index of RMA",
		"Serial No search fields",
		"Support Team rights on Serial No",
		"Issue full form",
	]
	site.profile.assert_not_called()
	site.technician.assert_not_called()
	site.frappe.db.set_default.assert_called_once_with(module.SERVICE_MANAGER_MADE, "1")


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]

	assert module.apply_service_desk() == []
	site.workspace.assert_not_called()
