# License: MIT

import sys
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.desk import search as module
from hub_erp.shared import property_setter_once


def setter_doc(made, values):
	"""A new Property Setter, which is kept under its name when it is inserted."""
	name = f"{values['doc_type']}-{values['field_name'] or 'main'}-{values['property']}"
	fields = {key: value for key, value in values.items() if key != "doctype"}
	return mock.Mock(insert=lambda: made.update({name: fields}))


@pytest.fixture
def site():
	"""A site where no flag is made yet, with the ERP's Global Search Settings listing nothing."""
	made = {}
	settings = SimpleNamespace(allowed_in_global_search=[])
	settings.append = lambda _table, row: settings.allowed_in_global_search.append(SimpleNamespace(**row))
	settings.save = mock.Mock()
	rebuild = mock.Mock()
	frappe = mock.MagicMock()
	with (
		mock.patch.object(module, "frappe", frappe),
		mock.patch.object(property_setter_once, "frappe", frappe),
		mock.patch.dict(
			sys.modules, {"frappe.utils.global_search": SimpleNamespace(rebuild_for_doctype=rebuild)}
		),
	):
		defaults = {}
		frappe.db.exists.side_effect = lambda _doctype, name: name in made
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		frappe.get_meta.return_value.has_field.return_value = True
		frappe.get_doc.side_effect = lambda doc: setter_doc(made, doc) if isinstance(doc, dict) else settings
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


def test_a_flag_staff_unticked_in_customize_form_is_not_made_again_by_the_next_run(site):
	"""Customize Form deletes the setter when a flag goes back to 0, the field's own value."""
	module.apply_search()
	del site.made["RMA-customer-in_global_search"]
	site.rebuild.reset_mock()

	assert module.apply_search() == []
	assert "RMA-customer-in_global_search" not in site.made
	site.rebuild.assert_not_called()
