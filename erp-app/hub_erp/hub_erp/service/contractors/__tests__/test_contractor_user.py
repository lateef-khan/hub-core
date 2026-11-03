# License: MIT
"""Who is a contractor user, on a small fake database. That `contractors_of` reads the real Portal User table of a real
ERPNext is checked on a test site, in `test_live_contractor_sign_in.py`."""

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


def make_get_all(portal):
	"""`frappe.get_all` for the two reads of `contractors_of`. `portal` says, for each person, the Suppliers whose Portal
	Users name them."""

	def get_all(doctype, filters, pluck, order_by=None):
		if doctype == "Portal User":
			assert (filters["parenttype"], pluck) == ("Supplier", "parent")
			return list(portal.get(filters["user"], []))

		assert (doctype, order_by, pluck) == ("Supplier", "name asc", "name")
		return sorted(
			row["name"]
			for row in SUPPLIERS
			if row["name"] in filters["name"][1]
			and row["disabled"] == filters["disabled"]
			and row["supplier_group"] in filters["supplier_group"][1]
		)

	return get_all


@pytest.fixture
def site():
	"""A site whose contractor group is "Contractors", with "Regional Contractors" under it. `site.portal` says, for each
	person, the Suppliers whose Portal Users name them: it starts with Sam on "Acme Repair"."""
	portal = {"sam@acme.example": ["Acme Repair"]}
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.settings, "contractor_group", return_value="Contractors") as group,
		mock.patch.object(module.explorer, "groups_under", side_effect=lambda g: [g, "Regional Contractors"]),
	):
		frappe.session.user = "sam@acme.example"
		frappe.PermissionError = Denied
		frappe.get_all.side_effect = make_get_all(portal)
		frappe.db.get_value.return_value = "Website User"
		frappe.throw.side_effect = throw
		yield mock.Mock(frappe=frappe, portal=portal, group=group)


def test_a_person_in_the_portal_users_of_a_contractor_is_a_contractor_user(site):
	assert module.contractors_of() == ["Acme Repair"]
	assert module.is_contractor_user() is True


def test_a_person_in_two_contractors_has_both_and_the_group_under_the_contractor_group_counts(site):
	site.portal["sam@acme.example"] = ["Bolt Service", "Acme Repair"]

	assert module.contractors_of() == ["Acme Repair", "Bolt Service"]


def test_a_disabled_contractor_gives_no_access(site):
	site.portal["sam@acme.example"] = ["Old Co"]

	assert module.contractors_of() == []


def test_a_supplier_outside_the_contractor_group_gives_no_access(site):
	site.portal["sam@acme.example"] = ["Parts Inc"]

	assert module.contractors_of() == []


def test_a_person_taken_out_of_the_portal_users_is_no_contractor_user_at_the_next_call(site):
	assert module.is_contractor_user() is True

	site.portal["sam@acme.example"] = []

	assert module.is_contractor_user() is False


def test_a_customer_is_in_no_portal_users_of_a_contractor_and_has_no_access(site):
	assert module.contractors_of("jane@customer.example") == []


def test_a_desk_user_is_not_a_contractor_user_even_when_listed(site):
	site.frappe.db.get_value.return_value = "System User"

	assert module.contractors_of() == []


def test_a_guest_is_not_a_contractor_user(site):
	assert module.contractors_of("Guest") == []


def test_with_no_contractor_group_in_support_settings_nobody_is_a_contractor_user(site):
	site.group.return_value = ""

	assert module.contractors_of() == []


def test_the_check_gives_the_contractors_and_refuses_a_person_who_has_none(site):
	assert module.check_contractor() == ["Acme Repair"]

	site.portal["sam@acme.example"] = []
	with pytest.raises(Denied):
		module.check_contractor()


def test_a_contractor_user_lands_on_field_service_after_any_sign_in(site):
	assert module.home_page("sam@acme.example") == "field-service"


def test_anyone_else_keeps_frappes_landing(site):
	site.portal["buyer@parts.example"] = ["Parts Inc"]

	assert module.home_page("buyer@parts.example") is None
	assert module.home_page("Guest") is None
