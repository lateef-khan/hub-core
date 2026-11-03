# License: MIT

from unittest import mock

import pytest

from hub_erp.service import field_service as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "get_fullname", return_value="Dan Reyes"),
		mock.patch.object(module, "is_contractor_user", return_value=False),
		mock.patch.object(module, "contractors_of", return_value=[]),
	):
		frappe.session.user = "dan@example.com"
		frappe.has_permission.return_value = True
		yield frappe


def test_a_person_who_may_read_a_task_may_open_field_service(site):
	assert module.may_open() is True
	site.has_permission.assert_called_once_with("Task", "read", user="dan@example.com")


def test_a_person_who_may_not_read_a_task_and_is_no_contractor_may_not_open_it(site):
	site.has_permission.return_value = False

	assert module.may_open() is False


def test_a_contractor_user_may_open_it_without_any_right_on_a_task(site):
	site.has_permission.return_value = False

	with mock.patch.object(module, "is_contractor_user", return_value=True) as is_contractor:
		assert module.may_open() is True

	is_contractor.assert_called_once_with("dan@example.com")


def test_a_guest_may_not_open_it_and_is_not_asked_about_their_rights(site):
	site.session.user = "Guest"

	assert module.may_open() is False
	site.has_permission.assert_not_called()


def test_the_apps_screen_shows_the_tile_to_those_who_may_open_the_page(site):
	assert module.has_app_permission() is True
	site.has_permission.return_value = False
	assert module.has_app_permission() is False
	with mock.patch.object(module, "is_contractor_user", return_value=True):
		assert module.has_app_permission() is True


@pytest.mark.parametrize(
	("path", "back"),
	[
		("/field-service", "%2Ffield-service"),
		("/field-service/TASK-0001", "%2Ffield-service%2FTASK-0001"),
		# A person is only sent back to the page, never to another address that was put in the link.
		("/field-servicex", "%2Ffield-service"),
		("https://example.com/field-service", "%2Ffield-service"),
		(None, "%2Ffield-service"),
	],
)
def test_the_login_page_brings_the_person_back_to_the_page_they_asked_for(path, back):
	assert module.login_url(path) == f"/login?redirect-to={back}"


def test_the_page_tells_the_app_who_signed_in_the_company_and_the_desk_theme(site):
	site.get_website_settings.side_effect = {"app_name": "Acme Fitness", "app_logo": "/files/logo.png"}.get
	site.get_cached_value.return_value = "System User"
	site.db.get_value.return_value = "Dark"

	boot = module.page_boot()

	assert boot == {
		"user": "dan@example.com",
		"full_name": "Dan Reyes",
		"brand_name": "Acme Fitness",
		"brand_logo": "/files/logo.png",
		"is_desk_user": True,
		"desk_theme": "Dark",
		"desk": {"title": "ERP", "logo": "/assets/hub_erp/images/app_drawer/erp.svg", "route": "/desk"},
		"is_contractor": False,
		"companies": [],
	}
	site.db.get_value.assert_called_once_with("User", "dan@example.com", "desk_theme")


def test_the_page_tells_a_contractor_user_their_contractors_so_the_app_makes_the_contractor_calls(site):
	site.get_website_settings.return_value = None
	site.get_system_settings.return_value = None
	site.get_cached_value.return_value = "Website User"
	site.db.get_value.return_value = None

	with mock.patch.object(module, "contractors_of", return_value=["Acme Repair", "Bolt Service"]) as of:
		boot = module.page_boot()

	of.assert_called_once_with("dan@example.com")
	assert boot["is_contractor"] is True
	assert boot["companies"] == ["Acme Repair", "Bolt Service"]


def test_a_user_with_no_desk_theme_is_light_and_a_website_user_is_not_a_desk_user(site):
	site.get_website_settings.return_value = None
	site.get_system_settings.return_value = None
	site.get_cached_value.return_value = "Website User"
	site.db.get_value.return_value = None

	boot = module.page_boot()

	assert boot["desk_theme"] == "Light"
	assert boot["is_desk_user"] is False
	assert boot["brand_name"] == "Field Service"
	assert boot["brand_logo"] is None


def test_the_company_name_comes_from_system_settings_when_website_settings_has_none(site):
	site.get_website_settings.return_value = None
	site.get_system_settings.return_value = "Acme Fitness"

	assert module.brand_name() == "Acme Fitness"
