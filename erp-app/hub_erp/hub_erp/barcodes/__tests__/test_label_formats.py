# License: MIT

from unittest import mock

import jinja2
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
	bin_label = state["docs"][("Print Format", "Bin Label")]
	assert bin_label["doc_type"] == "Warehouse"


def test_a_label_prints_a_code_or_name_with_markup_characters_as_text():
	# The framework's print environment does not autoescape, so the template must.
	env = jinja2.Environment(autoescape=False)
	part = env.from_string(module.PART_LABEL_HTML).render(
		doc={"item_code": "A&B-1", "item_name": "Bolt <M8>"}
	)
	assert 'data-barcode-value="A&amp;B-1"' in part
	assert '<div class="code">A&amp;B-1</div>' in part
	assert '<div class="name">Bolt &lt;M8&gt;</div>' in part
	bin_label = env.from_string(module.BIN_LABEL_HTML).render(doc={"name": "Shelf <3> - SC"})
	assert 'data-barcode-value="Shelf &lt;3&gt; - SC"' in bin_label
	assert '<div class="code">Shelf &lt;3&gt; - SC</div>' in bin_label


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
