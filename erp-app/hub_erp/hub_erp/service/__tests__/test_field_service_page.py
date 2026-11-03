# License: MIT

import importlib
from types import SimpleNamespace
from unittest import mock

import pytest

# The page's file is www/field-service.py, which an import statement cannot name.
page = importlib.import_module("hub_erp.www.field-service")


class Redirected(Exception):
	pass


class NotPermitted(Exception):
	pass


@pytest.fixture
def frappe():
	with (
		mock.patch.object(page, "frappe") as frappe,
		mock.patch.object(page, "_", side_effect=lambda text: text),
		mock.patch.object(page.field_service, "frappe", frappe),
		mock.patch.object(page.field_service, "is_contractor_user", return_value=False),
	):
		frappe.Redirect = Redirected
		frappe.PermissionError = NotPermitted
		frappe.session.user = "dan@example.com"
		frappe.local.request.path = "/field-service/TASK-0001"
		frappe.local.flags = SimpleNamespace()
		frappe.has_permission.return_value = True
		yield frappe


def test_a_guest_goes_to_the_login_page_and_comes_back_to_the_job(frappe):
	frappe.session.user = "Guest"

	with pytest.raises(Redirected):
		page.get_context(SimpleNamespace())

	assert frappe.local.flags.redirect_location == "/login?redirect-to=%2Ffield-service%2FTASK-0001"


def test_a_customer_who_opens_it_gets_frappes_not_permitted_page(frappe):
	frappe.has_permission.return_value = False

	with pytest.raises(NotPermitted):
		page.get_context(SimpleNamespace())


def test_a_contractor_user_gets_the_page_with_no_right_on_a_task(frappe):
	frappe.has_permission.return_value = False

	with (
		mock.patch.object(page.field_service, "is_contractor_user", return_value=True),
		mock.patch.object(page.field_service, "page_boot", return_value={"is_contractor": True}),
	):
		context = page.get_context(SimpleNamespace())

	assert context.field_service_boot == {"is_contractor": True}


def test_a_person_who_may_read_a_task_gets_the_page_with_what_the_app_starts_from(frappe):
	with mock.patch.object(page.field_service, "page_boot", return_value={"user": "dan@example.com"}):
		context = page.get_context(SimpleNamespace())

	assert context.field_service_boot == {"user": "dan@example.com"}
	assert context.no_cache == 1
	assert context.title == "Field Service"
