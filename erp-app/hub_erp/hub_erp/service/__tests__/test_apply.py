# License: MIT

from unittest import mock

import pytest

from hub_erp.service import apply as module

FIELDS = (
	"apply_custom_fields",
	"apply_case_issue_types",
	"apply_rma_custom_fields",
	"apply_billing_custom_fields",
	"apply_dealer_fields",
	"apply_contractor_fields",
	"apply_issue_type_tree",
)
SEEDS = {
	"apply_defaults": ["warranty_starts_on"],
	"seed_types": ["Refund"],
	"seed_resolution_types": ["Guidance given"],
	"seed_issue_type_root": ["All Issue Types"],
	"seed_dealer_group": ["dealer_group"],
	"seed_contractor_setup": ["contractor_group"],
	"apply_offer_notifications": ["New contractor offer", "Contractor job accepted"],
	"apply_review_notifications": ["Result sent back"],
	"apply_dispatcher_rule": ["Visits that need a person"],
	"seed_row": ["Task on the map"],
}


@pytest.fixture
def site():
	calls = mock.Mock()
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
		calls.frappe = frappe
		for name in FIELDS:
			patch = mock.patch.object(module, name)
			calls.attach_mock(patch.start(), name)
		for name, written in SEEDS.items():
			patch = mock.patch.object(module, name, return_value=written)
			calls.attach_mock(patch.start(), name)
		patch = mock.patch.object(module, "apply_override_rights", return_value=["Maintenance Manager"])
		calls.attach_mock(patch.start(), "apply_override_rights")
		yield calls
		mock.patch.stopall()


def test_the_fields_are_made_and_no_seed_or_right_is_written(site):
	module.apply_service_fields()
	for name in FIELDS:
		getattr(site, name).assert_called_once_with()
	for name in SEEDS:
		getattr(site, name).assert_not_called()
	site.apply_override_rights.assert_not_called()


def test_the_seeds_are_written_and_no_field_is_made(site):
	assert module.seed_service() == [
		"warranty_starts_on",
		"Refund",
		"Guidance given",
		"All Issue Types",
		"dealer_group",
		"contractor_group",
		"New contractor offer",
		"Contractor job accepted",
		"Result sent back",
		"Visits that need a person",
		"Task on the map",
		"Coverage Override rights of Maintenance Manager",
	]
	for name in FIELDS:
		getattr(site, name).assert_not_called()


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_service_fields() is None
	assert module.seed_service() == []
	assert site.mock_calls == []
