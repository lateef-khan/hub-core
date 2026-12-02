# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import contractor_user

# The framework loads the controller of `www/field-service.html` as the module `hub_erp.www.field_service` (it turns a "-" in the
# file name into "_"), so a normal import fails if the file is named any other way.
from hub_erp.www import field_service as page

NOT_FOR_YOU = "Field Service is for field staff and contractors. Ask the office if you need access."


class Redirected(Exception):
	pass


class NotPermitted(Exception):
	pass


def throw(message, exception):
	raise exception(message)


@pytest.fixture
def frappe():
	with (
		mock.patch.object(page, "frappe") as frappe,
		mock.patch.object(page, "_", side_effect=lambda text: text),
		mock.patch.object(page.field_service, "frappe", frappe),
		mock.patch.object(page.field_service, "is_contractor_user", return_value=False),
		mock.patch.object(contractor_user, "_", side_effect=lambda text: text),
	):
		frappe.Redirect = Redirected
		frappe.PermissionError = NotPermitted
		frappe.throw.side_effect = throw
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


def test_a_customer_who_opens_it_is_told_it_is_for_field_staff_and_contractors(frappe):
	frappe.has_permission.return_value = False

	with pytest.raises(NotPermitted, match=NOT_FOR_YOU):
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
	# The portal's side menu (the Portal Settings rows) shows, with Field Service marked.
	assert context.show_sidebar is True
