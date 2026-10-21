# License: MIT

from unittest import mock

import pytest

from hub_erp.typed_attachments import apply as module


class Site:
	"""A site's File Document Type list and its defaults."""

	def __init__(self, types=()):
		self.types = set(types)
		self.defaults = {}
		self.made = []

	def exists(self, doctype, name):
		assert doctype == "File Document Type"
		return name in self.types

	def get_doc(self, values):
		assert values["doctype"] == "File Document Type"
		document = mock.Mock()
		document.insert.side_effect = lambda: (
			self.types.add(values["document_type"]),
			self.made.append(values["document_type"]),
		)
		return document


@pytest.fixture
def site(request):
	site = Site(**getattr(request, "param", {}))
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "create_custom_fields"),
	):
		frappe.db.exists.side_effect = site.exists
		frappe.get_doc.side_effect = site.get_doc
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
		yield site


def test_a_new_site_starts_with_the_common_types(site):
	module.apply_typed_attachments()
	assert site.made == ["Owner manual", "Service manual", "Spec sheet", "Photo", "Drawing"]


def test_a_second_run_makes_nothing(site):
	module.apply_typed_attachments()
	assert module.apply_typed_attachments() == []
	assert len(site.made) == 5


def test_a_type_that_staff_deleted_is_not_made_again(site):
	module.apply_typed_attachments()
	site.types.discard("Photo")
	module.apply_typed_attachments()
	assert "Photo" not in site.types


@pytest.mark.parametrize("site", [{"types": ["Spec sheet"]}], indirect=True)
def test_a_type_the_site_already_has_is_left_as_it_is(site):
	module.apply_typed_attachments()
	assert "Spec sheet" not in site.made
