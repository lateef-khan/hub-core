# License: MIT

from unittest import mock

import pytest

from hub_erp.barcodes import label_formats as module


@pytest.fixture
def site():
	"""A site holding the Print Formats and site defaults the test gives it."""
	with mock.patch.object(module, "frappe") as frappe:
		state = {"docs": {}, "defaults": {}}
		frappe.db.get_default.side_effect = lambda key: state["defaults"].get(key)
		frappe.db.set_default.side_effect = lambda key, value: state["defaults"].__setitem__(key, value)
		frappe.db.exists.side_effect = lambda doctype, name: (doctype, name) in state["docs"]
		frappe.get_doc.side_effect = lambda values: mock.Mock(
			insert=lambda: state["docs"].__setitem__((values["doctype"], values["name"]), values)
		)
		yield frappe, state


def test_a_new_site_gets_a_part_label_for_item_and_a_bin_label_for_warehouse(site):
	_frappe, state = site
	assert module.apply_label_formats() == ["Part Label", "Bin Label"]
	part = state["docs"][("Print Format", "Part Label")]
	assert (part["doc_type"], part["print_format_type"], part["custom_format"]) == ("Item", "Jinja", 1)
	assert 'data-barcode-value="{{ doc.item_code | e }}"' in part["html"]
	assert "{{ doc.item_name }}" in part["html"]
	bin_label = state["docs"][("Print Format", "Bin Label")]
	assert bin_label["doc_type"] == "Warehouse"
	assert 'data-barcode-value="{{ doc.name | e }}"' in bin_label["html"]


def test_the_next_migrate_makes_nothing(site):
	frappe, _state = site
	module.apply_label_formats()
	frappe.get_doc.reset_mock()
	assert module.apply_label_formats() == []
	frappe.get_doc.assert_not_called()


def test_a_format_a_user_made_first_is_not_replaced(site):
	_frappe, state = site
	state["docs"][("Print Format", "Part Label")] = {"html": "our own label"}
	assert module.apply_label_formats() == ["Bin Label"]
	assert state["docs"][("Print Format", "Part Label")] == {"html": "our own label"}


def test_a_format_a_user_deleted_after_the_first_run_stays_deleted(site):
	_frappe, state = site
	module.apply_label_formats()
	del state["docs"][("Print Format", "Bin Label")]
	assert module.apply_label_formats() == []
	assert ("Print Format", "Bin Label") not in state["docs"]
