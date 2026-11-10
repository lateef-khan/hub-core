# License: MIT

import sys
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.desk import search as module


@pytest.fixture
def site():
	"""A site where no flag is made yet, with ERPNext's Global Search Settings listing nothing."""
	made = {}
	settings = SimpleNamespace(allowed_in_global_search=[])
	settings.append = lambda _table, row: settings.allowed_in_global_search.append(SimpleNamespace(**row))
	settings.save = mock.Mock()
	rebuild = mock.Mock()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(
			module, "ensure_document", side_effect=lambda _doctype, name, values: made.update({name: values})
		),
		mock.patch.dict(
			sys.modules, {"frappe.utils.global_search": SimpleNamespace(rebuild_for_doctype=rebuild)}
		),
	):
		frappe.db.exists.side_effect = lambda _doctype, name: name in made
		frappe.get_meta.return_value.has_field.return_value = True
		frappe.get_doc.return_value = settings
		yield SimpleNamespace(frappe=frappe, made=made, settings=settings, rebuild=rebuild)


def test_a_contacts_phone_rows_are_flagged_so_ctrl_k_finds_the_contact_by_the_start_of_any_of_its_numbers(
	site,
):
	changed = module.apply_search()

	assert "Contact" in changed
	assert site.made["Contact Phone-phone-in_global_search"] == {
		"doctype_or_field": "DocField",
		"doc_type": "Contact Phone",
		"field_name": "phone",
		"property": "in_global_search",
		"property_type": "Check",
		"value": "1",
	}
	assert "Contact" in [row.document_type for row in site.settings.allowed_in_global_search]
	site.rebuild.assert_any_call("Contact")


def test_a_second_run_changes_nothing_and_rebuilds_nothing(site):
	module.apply_search()
	site.rebuild.reset_mock()

	assert module.apply_search() == []
	site.rebuild.assert_not_called()
