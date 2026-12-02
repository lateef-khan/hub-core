# License: MIT

import importlib
import sys
import types
from unittest import mock

from hub_erp.s3 import shared_objects


class FileTable:
	"""The File rows of a site, answering `frappe.db.exists` for a `file_url` and a `name != ...` filter."""

	def __init__(self, *rows):
		self.rows = rows

	def exists(self, doctype, filters):
		assert doctype == "File"
		operator, other = filters["name"]
		assert operator == "!="
		return next(
			(row.name for row in self.rows if row.file_url == filters["file_url"] and row.name != other), None
		)


def file(name: str, file_url: str):
	return types.SimpleNamespace(name=name, file_url=file_url)


def fake_s3_app():
	"""The S3 app's `file_hooks`, with the `on_trash` it has: delete the object at the File's `/s3/` key."""
	deleted = []
	file_hooks = types.ModuleType("erpnext_s3_integration.file_hooks")

	def on_trash(file_doc, method):
		if not file_doc.file_url or not file_doc.file_url.startswith("/s3/"):
			return
		deleted.append(file_doc.file_url.replace("/s3/", "", 1))

	file_hooks.on_trash = on_trash
	package = types.ModuleType("erpnext_s3_integration")
	package.file_hooks = file_hooks
	return {"erpnext_s3_integration": package, "erpnext_s3_integration.file_hooks": file_hooks}, deleted


def delete(trashed, table: FileTable, install=shared_objects.install):
	"""Runs `install`, then the S3 app's File `on_trash` the way the framework does. Returns the deleted S3 keys."""
	modules, deleted = fake_s3_app()
	with (
		mock.patch.dict(sys.modules, modules),
		mock.patch.object(shared_objects, "frappe") as frappe,
	):
		frappe.db.exists.side_effect = table.exists
		install()
		on_trash = importlib.import_module("erpnext_s3_integration.file_hooks").on_trash
		on_trash(trashed, "on_trash")
	return deleted


def test_deleting_a_file_whose_object_another_file_uses_keeps_the_object():
	original = file("a1b2c3", "/s3/private/9f8e-invoice.pdf")
	amended_copy = file("d4e5f6", "/s3/private/9f8e-invoice.pdf")
	assert delete(original, FileTable(original, amended_copy)) == []


def test_deleting_the_only_file_with_an_object_deletes_the_object():
	only = file("a1b2c3", "/s3/private/9f8e-invoice.pdf")
	other = file("d4e5f6", "/s3/private/7a6b-quote.pdf")
	assert delete(only, FileTable(only, other)) == ["private/9f8e-invoice.pdf"]


def test_installing_twice_wraps_on_trash_once():
	modules, _deleted = fake_s3_app()
	with mock.patch.dict(sys.modules, modules):
		shared_objects.install()
		first = modules["erpnext_s3_integration.file_hooks"].on_trash
		shared_objects.install()
		assert modules["erpnext_s3_integration.file_hooks"].on_trash is first


def test_install_does_nothing_when_the_s3_app_is_not_on_the_bench():
	with mock.patch.dict(sys.modules, {"erpnext_s3_integration": None}):
		shared_objects.install()


class Document:
	"""The framework's `Document.run_method` for a File: it looks the doc_events hook up by its dotted name at
	each call, after the controller's own method runs."""

	def run_method(self, method, *args, **kwargs):
		getattr(importlib.import_module("erpnext_s3_integration.file_hooks"), method)(self, method)


class File(shared_objects.KeepsSharedObject, Document):
	def __init__(self, name: str, file_url: str):
		self.name = name
		self.file_url = file_url


def delete_doc(trashed: File, table: FileTable):
	"""Deletes `trashed` the way `frappe.delete_doc` does, in a process that ran no `install()` (`bench
	execute`, a console, a script). Returns the deleted S3 keys."""
	modules, deleted = fake_s3_app()
	with (
		mock.patch.dict(sys.modules, modules),
		mock.patch.object(shared_objects, "frappe") as frappe,
	):
		frappe.db.exists.side_effect = table.exists
		trashed.run_method("on_trash")
	return deleted


def test_deleting_a_file_in_a_process_with_no_install_keeps_an_object_another_file_uses():
	# Two Exploded Views of twin drawings: the framework gave both SVG Files one URL, as their content is the same.
	old_svg = File("a1b2c3", "/s3/private/files/7c1d-115314.svg")
	twin_svg = File("d4e5f6", "/s3/private/files/7c1d-115314.svg")
	assert delete_doc(old_svg, FileTable(old_svg, twin_svg)) == []


def test_deleting_the_last_file_with_an_object_in_a_process_with_no_install_deletes_the_object():
	last_svg = File("d4e5f6", "/s3/private/files/7c1d-115314.svg")
	assert delete_doc(last_svg, FileTable(last_svg)) == ["private/files/7c1d-115314.svg"]


def test_the_file_class_hooks_py_builds_keeps_a_shared_object():
	from hub_erp import hooks

	# The framework's `_get_extended_class`: the mixins of `extend_doctype_class`, last one first, then the controller.
	mixins = [
		getattr(importlib.import_module(module), attribute)
		for module, _, attribute in (
			path.rpartition(".") for path in reversed(hooks.extend_doctype_class["File"])
		)
	]
	file_class = type("ExtendedFile", (*mixins, Document), {})
	old_svg = file_class.__new__(file_class)
	old_svg.name, old_svg.file_url = "a1b2c3", "/s3/private/files/7c1d-115314.svg"
	assert delete_doc(old_svg, FileTable(old_svg, File("d4e5f6", "/s3/private/files/7c1d-115314.svg"))) == []
