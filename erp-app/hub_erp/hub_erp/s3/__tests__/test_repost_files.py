# License: MIT

import importlib
import sys
import types
from unittest import mock


def fake_s3_app():
	"""The S3 app's `file_hooks`, with the `write_file` hook it has: upload the File's bytes and point `file_url` at
	its key, in place of the framework's write to the disk."""
	file_hooks = types.ModuleType("erpnext_s3_integration.file_hooks")

	def write_file(file_doc):
		file_doc.file_url = f"/s3/private/{file_doc.file_name}"
		return {"file_name": file_doc.file_name, "file_url": file_doc.file_url}

	file_hooks.write_file = write_file
	package = types.ModuleType("erpnext_s3_integration")
	package.file_hooks = file_hooks
	return {"erpnext_s3_integration": package, "erpnext_s3_integration.file_hooks": file_hooks}


class Document:
	"""The framework's File for a new private File: `run_method("before_insert")` runs File's `before_insert`, which
	saves the bytes with the `write_file` hook, looked up by its dotted name, or on the disk when no app has one."""

	def run_method(self, method, *args, **kwargs):
		getattr(self, method)()

	def before_insert(self):
		write_file = importlib.import_module("erpnext_s3_integration.file_hooks").write_file
		write_file(self)

	def save_file_on_filesystem(self):
		self.file_url = f"/private/files/{self.file_name}"
		return {"file_name": self.file_name, "file_url": self.file_url}


def file_class():
	"""The File class hooks.py builds: the framework's `_get_extended_class` puts the mixins of
	`extend_doctype_class`, last one first, in front of the controller."""
	from hub_erp import hooks

	mixins = [
		getattr(importlib.import_module(module), attribute)
		for module, _, attribute in (
			path.rpartition(".") for path in reversed(hooks.extend_doctype_class["File"])
		)
	]
	return type("ExtendedFile", (*mixins, Document), {})


def insert(file_name, attached_to_doctype, attached_to_field, modules):
	"""Inserts a private File the way the framework does, in a process that ran no `install()` (a background job,
	`bench execute`). Returns its `file_url`."""
	cls = file_class()
	new_file = cls.__new__(cls)
	new_file.file_name = file_name
	new_file.file_url = None
	new_file.attached_to_doctype = attached_to_doctype
	new_file.attached_to_field = attached_to_field
	with mock.patch.dict(sys.modules, modules):
		new_file.run_method("before_insert")
	return new_file.file_url


def test_the_data_file_of_a_repost_stays_on_the_disk():
	# What the ERP's `stock_ledger.create_file` makes for Repost Item Valuation ooaronvkva.
	file_url = insert(
		"repost_item_valuation-ooaronvkva.json.gz",
		"Repost Item Valuation",
		"reposting_data_file",
		fake_s3_app(),
	)

	assert file_url == "/private/files/repost_item_valuation-ooaronvkva.json.gz"


def test_another_file_goes_to_s3():
	file_url = insert("9f8e-invoice.pdf", "Sales Invoice", None, fake_s3_app())

	assert file_url == "/s3/private/9f8e-invoice.pdf"


def test_install_does_nothing_when_the_s3_app_is_not_on_the_bench():
	from hub_erp.s3 import repost_files

	with mock.patch.dict(sys.modules, {"erpnext_s3_integration": None}):
		repost_files.install()
