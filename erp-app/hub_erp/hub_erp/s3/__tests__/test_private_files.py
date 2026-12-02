# License: MIT

import sys
import types
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.s3 import private_files


class Refused(Exception):
	pass


def file(name="a1b2c3", is_private=1, owner="staff@example.com", attached_to=("Sales Order", "SO-0001")):
	doctype, record = attached_to or (None, None)
	return SimpleNamespace(
		name=name, is_private=is_private, owner=owner, attached_to_doctype=doctype, attached_to_name=record
	)


def can_read(readable_records):
	"""The File read rule of the framework version 16 (`frappe.has_permission` on a File: the "All" role's read, then
	`frappe.core.doctype.file.file.has_permission`), with `readable_records` as `{user: {(doctype, name)}}`."""

	def has_permission(doctype, ptype, doc, user):
		assert (doctype, ptype) == ("File", "read")
		if user == "Guest":
			return False  # Guest has no role with File read
		if user == "Administrator" or not doc.is_private or doc.owner == user:
			return True
		return (doc.attached_to_doctype, doc.attached_to_name) in readable_records.get(user, set())

	return has_permission


class Request:
	"""One call of get_file as `user`, with `files` the File rows of the key's URL and the S3 app's own
	get_file replaced by a mock."""

	def __init__(self, user: str, form: dict, files: list, readable_records=None):
		self.upstream = mock.Mock(return_value="upstream reply")
		api = types.ModuleType("erpnext_s3_integration.api")
		api.get_file = self.upstream
		rule = can_read(readable_records or {})
		with (
			mock.patch.object(private_files, "frappe") as self.frappe,
			mock.patch.dict(sys.modules, {"erpnext_s3_integration.api": api}),
		):
			self.frappe.PermissionError = Refused
			self.frappe.session.user = user
			self.frappe.form_dict = form
			self.frappe.get_all.return_value = [
				SimpleNamespace(name=f.name, is_private=f.is_private) for f in files
			]
			self.frappe.get_doc.side_effect = lambda _doctype, name: next(f for f in files if f.name == name)
			self.frappe.has_permission.side_effect = lambda doctype, ptype, doc: rule(
				doctype, ptype, doc, user
			)
			try:
				self.result = private_files.get_file()
				self.refused = False
			except Refused:
				self.refused = True

	@property
	def served(self):
		return (self.refused, self.result) == (False, "upstream reply")


SECRET = {"key": "private/files/9f8e-invoice.pdf"}


@pytest.mark.parametrize("user", ["Guest", ""])
def test_a_visitor_who_is_not_signed_in_is_refused_a_private_file_before_the_s3_app_sees_it(user):
	request = Request(user, SECRET, [file()])
	assert request.refused
	request.upstream.assert_not_called()
	request.frappe.get_all.assert_called_once_with(
		"File", filters={"file_url": "/s3/private/files/9f8e-invoice.pdf"}, fields=["name", "is_private"]
	)


def test_a_signed_in_user_who_cannot_read_the_file_is_refused_a_private_file():
	request = Request(
		"customer@example.com", SECRET, [file()], {"customer@example.com": {("Sales Order", "SO-0002")}}
	)
	assert request.refused
	request.upstream.assert_not_called()


def test_the_owner_of_a_private_file_gets_the_s3_apps_answer():
	request = Request("staff@example.com", SECRET, [file(owner="staff@example.com")])
	assert request.served
	request.upstream.assert_called_once_with()


def test_a_user_who_can_read_the_record_the_file_is_attached_to_gets_the_s3_apps_answer():
	request = Request(
		"customer@example.com", SECRET, [file()], {"customer@example.com": {("Sales Order", "SO-0001")}}
	)
	assert request.served


def test_a_shared_object_is_served_when_the_user_can_read_one_of_the_files_that_share_it():
	files = [
		file("a1b2c3", attached_to=("Sales Order", "SO-0001")),
		file("d4e5f6", attached_to=("Sales Order", "SO-0002")),
	]
	request = Request(
		"customer@example.com", SECRET, files, {"customer@example.com": {("Sales Order", "SO-0002")}}
	)
	assert request.served


@pytest.mark.parametrize("user", ["Guest", "customer@example.com"])
def test_anyone_gets_the_s3_apps_answer_for_a_public_file(user):
	request = Request(user, {"key": "files/logo.png"}, [file(is_private=0, attached_to=None)])
	assert request.served


@pytest.mark.parametrize("form", [{}, {"key": "files/unknown.png"}])
def test_a_missing_key_or_an_unknown_file_is_left_to_the_s3_app_to_answer(form):
	request = Request("Guest", form, [])
	assert request.served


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
