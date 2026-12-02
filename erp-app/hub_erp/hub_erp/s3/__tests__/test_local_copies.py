# License: MIT

import importlib
from unittest import mock

import pytest

from hub_erp.s3 import local_copies


class FrappeFile:
	"""The framework's File insert, as far as the disk goes: its `before_insert` writes the bytes and sets a local
	`file_url`; with S3 on, the S3 app's `before_insert` hook then points `file_url` at the object."""

	def __init__(self, site, file_url, writes, s3=True):
		self.site, self.file_url, self.writes, self.s3 = site, file_url, writes, s3

	def before_insert(self):
		if self.writes:
			self.site.write(self.writes)
			self.file_url = self.writes

	def after_insert(self):
		pass

	def insert(self):
		# The framework's `run_method("before_insert")`: the controller's method, then the doc_events hooks.
		self.before_insert()
		if self.s3:
			self.file_url = "/s3/" + self.file_url.lstrip("/")
		self.after_insert()


class File(local_copies.DropsLocalCopy, FrappeFile):
	pass


class Site:
	"""The site's files folders under `tmp_path`, its File rows, and the transaction's after-commit callbacks."""

	def __init__(self, tmp_path):
		self.root = tmp_path
		self.rows = []
		self.after_commit = []

	def path(self, file_url):
		scope = "private" if file_url.startswith("/private/") else "public"
		return self.root / scope / "files" / file_url.split("/files/", 1)[1]

	def write(self, file_url):
		self.path(file_url).parent.mkdir(parents=True, exist_ok=True)
		self.path(file_url).write_bytes(b"<svg/>")

	def on_disk(self, file_url):
		return self.path(file_url).exists()

	def insert(self, file, commit=True):
		frappe = mock.MagicMock()
		frappe.get_site_path.side_effect = lambda *parts: str(self.root.joinpath(*parts))
		frappe.db.exists.side_effect = lambda doctype, filters: any(
			url == filters["file_url"] for url in self.rows
		)
		frappe.db.after_commit.add.side_effect = self.after_commit.append
		with mock.patch.object(local_copies, "frappe", frappe):
			file.insert()
			self.rows.append(file.file_url)
			if commit:
				for callback in self.after_commit:
					callback()


@pytest.fixture
def site(tmp_path):
	return Site(tmp_path)


def test_an_upload_that_went_to_s3_leaves_no_copy_on_the_disk(site):
	upload = File(site, None, writes="/private/files/invoice.pdf")
	site.insert(upload)
	assert upload.file_url == "/s3/private/files/invoice.pdf"
	assert not site.on_disk("/private/files/invoice.pdf")


def test_an_exploded_view_import_leaves_neither_of_its_two_copies_on_the_disk(site):
	# Prod, view 100007, 2026-10-23: `file_manager.save_file` wrote 100007.svg, then File wrote 100007c916b8.svg.
	site.write("/private/files/100007.svg")
	svg = File(site, "/private/files/100007.svg", writes="/private/files/100007c916b8.svg")
	site.insert(svg)
	assert svg.file_url == "/s3/private/files/100007c916b8.svg"
	assert not site.on_disk("/private/files/100007.svg")
	assert not site.on_disk("/private/files/100007c916b8.svg")


def test_a_file_kept_on_the_disk_stays_there(site):
	# Dev with no bucket: the S3 app moves nothing.
	upload = File(site, None, writes="/private/files/invoice.pdf", s3=False)
	site.insert(upload)
	assert site.on_disk("/private/files/invoice.pdf")


def test_a_path_another_file_row_still_has_stays_on_the_disk(site):
	# A File from before the bucket, attached again: the framework gives the new File the old File's path.
	site.write("/private/files/manual.pdf")
	site.rows.append("/private/files/manual.pdf")
	again = File(site, "/private/files/manual.pdf", writes=None)
	site.insert(again)
	assert site.on_disk("/private/files/manual.pdf")


def test_a_public_path_the_file_was_given_stays_on_the_disk(site):
	site.write("/files/logo.png")
	logo = File(site, "/files/logo.png", writes="/files/logo4343a0.png")
	site.insert(logo)
	assert site.on_disk("/files/logo.png")
	assert not site.on_disk("/files/logo4343a0.png")


def test_a_file_in_a_subfolder_another_file_row_has_the_same_name_of_stays_on_the_disk(site):
	site.write("/private/files/x.pdf")
	site.rows.append("/private/files/x.pdf")
	upload = File(site, None, writes="/private/files/sub/x.pdf")
	site.insert(upload)
	assert site.on_disk("/private/files/x.pdf")
	assert not site.on_disk("/private/files/sub/x.pdf")


def test_an_insert_that_rolls_back_deletes_nothing(site):
	upload = File(site, None, writes="/private/files/invoice.pdf")
	site.insert(upload, commit=False)
	assert site.on_disk("/private/files/invoice.pdf")


def test_the_file_class_hooks_py_builds_leaves_no_copy_on_the_disk(site):
	from hub_erp import hooks

	# The framework's `_get_extended_class`: the mixins of `extend_doctype_class`, last one first, then the controller.
	mixins = [
		getattr(importlib.import_module(module), attribute)
		for module, _, attribute in (
			path.rpartition(".") for path in reversed(hooks.extend_doctype_class["File"])
		)
	]
	file_class = type("ExtendedFile", (*mixins, FrappeFile), {})
	upload = file_class(site, None, writes="/private/files/invoice.pdf")
	site.insert(upload)
	assert not site.on_disk("/private/files/invoice.pdf")
