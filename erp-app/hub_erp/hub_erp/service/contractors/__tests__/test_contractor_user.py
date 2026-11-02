# License: MIT

from unittest import mock

import pytest

from hub_erp.service.contractors import contractor_user as module

# The Suppliers of a small site: two contractors (one disabled), and a Supplier outside the contractor group.
SUPPLIERS = [
	{"name": "Acme Repair", "disabled": 0, "supplier_group": "Contractors"},
	{"name": "Bolt Service", "disabled": 0, "supplier_group": "Regional Contractors"},
	{"name": "Old Co", "disabled": 1, "supplier_group": "Contractors"},
	{"name": "Parts Inc", "disabled": 0, "supplier_group": "Parts"},
]


class Denied(Exception):
	pass


def throw(message, exc=Exception):
	raise exc(message)


def get_all(doctype, filters, order_by, pluck):
	"""The Suppliers the filters of `contractors_of` keep, as the database would."""
	assert (doctype, order_by, pluck) == ("Supplier", "name asc", "name")
	return sorted(
		row["name"]
		for row in SUPPLIERS
		if row["name"] in filters["name"][1]
		and row["disabled"] == filters["disabled"]
		and row["supplier_group"] in filters["supplier_group"][1]
	)


@pytest.fixture
def site():
	"""A site whose contractor group is "Contractors", with "Regional Contractors" under it. `site.portal` is the Suppliers whose
	Portal Users name the signed-in person; `site.user_type` is the person's user type."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.settings, "contractor_group", return_value="Contractors") as group,
		mock.patch.object(module.explorer, "groups_under", side_effect=lambda g: [g, "Regional Contractors"]),
		mock.patch.object(module, "get_parents_for_user") as portal,
	):
		frappe.session.user = "sam@acme.example"
		frappe.PermissionError = Denied
		frappe.get_all.side_effect = get_all
		frappe.db.get_value.return_value = "Website User"
		frappe.throw.side_effect = throw
		portal.return_value = ["Acme Repair"]
		yield mock.Mock(frappe=frappe, portal=portal, group=group)


def test_a_person_in_the_portal_users_of_a_contractor_is_a_contractor_user(site):
	assert module.contractors_of() == ["Acme Repair"]
	site.portal.assert_called_once_with("Supplier", "sam@acme.example")
	assert module.is_contractor_user() is True


def test_a_person_in_two_contractors_has_both_and_the_group_under_the_contractor_group_counts(site):
	site.portal.return_value = ["Bolt Service", "Acme Repair"]

	assert module.contractors_of() == ["Acme Repair", "Bolt Service"]


def test_a_disabled_contractor_gives_no_access(site):
	site.portal.return_value = ["Old Co"]

	assert module.contractors_of() == []


def test_a_supplier_outside_the_contractor_group_gives_no_access(site):
	site.portal.return_value = ["Parts Inc"]

	assert module.contractors_of() == []


def test_a_person_taken_out_of_the_portal_users_is_no_contractor_user_at_the_next_call(site):
	assert module.is_contractor_user() is True

	site.portal.return_value = []

	assert module.is_contractor_user() is False


def test_a_customer_is_in_no_portal_users_of_a_contractor_and_has_no_access(site):
	site.portal.return_value = []

	assert module.contractors_of("jane@customer.example") == []


def test_a_desk_user_is_not_a_contractor_user_even_when_listed(site):
	site.frappe.db.get_value.return_value = "System User"

	assert module.contractors_of() == []
	site.portal.assert_not_called()


def test_a_guest_is_not_asked_about_anything(site):
	assert module.contractors_of("Guest") == []
	site.portal.assert_not_called()
	site.frappe.db.get_value.assert_not_called()


def test_with_no_contractor_group_in_support_settings_nobody_is_a_contractor_user(site):
	site.group.return_value = ""

	assert module.contractors_of() == []
	site.portal.assert_not_called()


def test_the_check_gives_the_contractors_and_refuses_a_person_who_has_none(site):
	assert module.check_contractor() == ["Acme Repair"]

	site.portal.return_value = []
	with pytest.raises(Denied):
		module.check_contractor()


def test_a_contractor_user_lands_on_field_service_after_any_sign_in(site):
	assert module.home_page("sam@acme.example") == "field-service"


def test_anyone_else_keeps_frappes_landing(site):
	site.portal.return_value = ["Parts Inc"]

	assert module.home_page("buyer@parts.example") is None
	assert module.home_page("Guest") is None
