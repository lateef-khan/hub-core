# License: MIT

import sys
import types
from unittest import mock

import pytest

from hub_erp.s3 import private_files


class Refused(Exception):
	pass


class Request:
	"""One call of get_file as `user`, with the S3 app's own get_file replaced by a mock."""

	def __init__(self, user: str, form: dict, is_private):
		self.upstream = mock.Mock(return_value="upstream reply")
		api = types.ModuleType("erpnext_s3_integration.api")
		api.get_file = self.upstream
		with (
			mock.patch.object(private_files, "frappe") as self.frappe,
			mock.patch.dict(sys.modules, {"erpnext_s3_integration.api": api}),
		):
			self.frappe.PermissionError = Refused
			self.frappe.session.user = user
			self.frappe.form_dict = form
			self.frappe.db.get_value.return_value = is_private
			try:
				self.result = private_files.get_file()
				self.refused = False
			except Refused:
				self.refused = True


@pytest.mark.parametrize("user", ["Guest", ""])
def test_a_visitor_who_is_not_signed_in_is_refused_a_private_file_before_the_s3_app_sees_it(user):
	request = Request(user, {"key": "files/secret.pdf"}, is_private=1)
	assert request.refused
	request.upstream.assert_not_called()
	request.frappe.db.get_value.assert_called_once_with(
		"File", {"file_url": "/s3/files/secret.pdf"}, "is_private"
	)


def test_a_signed_in_user_gets_the_s3_apps_answer_for_a_private_file():
	request = Request("someone@example.com", {"key": "files/secret.pdf"}, is_private=1)
	assert (request.refused, request.result) == (False, "upstream reply")
	request.upstream.assert_called_once_with()


def test_a_visitor_who_is_not_signed_in_gets_the_s3_apps_answer_for_a_public_file():
	request = Request("Guest", {"key": "files/logo.png"}, is_private=0)
	assert (request.refused, request.result) == (False, "upstream reply")


@pytest.mark.parametrize("form", [{}, {"key": "files/unknown.png"}])
def test_a_missing_key_or_an_unknown_file_is_left_to_the_s3_app_to_answer(form):
	request = Request("Guest", form, is_private=None)
	assert (request.refused, request.result) == (False, "upstream reply")


class Missing(Exception):
	pass


def test_on_a_bench_without_the_s3_app_the_method_answers_404():
	with (
		mock.patch.object(private_files, "frappe") as frappe,
		mock.patch.dict(sys.modules, {"erpnext_s3_integration": None, "erpnext_s3_integration.api": None}),
	):
		frappe.DoesNotExistError = Missing
		frappe.form_dict = {"key": "files/logo.png"}
		with pytest.raises(Missing):
			private_files.get_file()
