# License: MIT

from unittest import mock

import pytest

from hub_erp.purchasing import email_template as module
from hub_erp.shared import property_setter_once

NAME = "Purchase Order to Supplier"
SETTER = "Purchase Order-main-default_email_template"


@pytest.fixture
def site():
	"""A site holding the Email Templates, Property Setters and site defaults the test gives it."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(property_setter_once, "frappe", frappe),
	):
		state = {"docs": {}, "defaults": {}}
		frappe.db.get_default.side_effect = lambda key: state["defaults"].get(key)
		frappe.db.set_default.side_effect = lambda key, value: state["defaults"].__setitem__(key, value)
		frappe.db.exists.side_effect = lambda doctype, name: (doctype, name) in state["docs"]

		def get_doc(values):
			name = values.get("name") or f"{values['doc_type']}-main-{values['property']}"
			return mock.Mock(insert=lambda: state["docs"].__setitem__((values["doctype"], name), values))

		frappe.get_doc.side_effect = get_doc
		yield frappe, state


def test_a_new_site_gets_the_starting_template_as_purchase_orders_default_email_template(site):
	_frappe, state = site
	assert module.apply_po_email_template() == [f"made {NAME}", "set Purchase Order default_email_template"]
	template = state["docs"][("Email Template", NAME)]
	assert template["reference_doctype"] == "Purchase Order"
	assert "{{ name }}" in template["subject"]
	assert "{{ supplier_name }}" in template["response"]
	setter = state["docs"][("Property Setter", SETTER)]
	assert (setter["doctype_or_field"], setter["doc_type"], setter["property"], setter["value"]) == (
		"DocType",
		"Purchase Order",
		"default_email_template",
		NAME,
	)


def test_the_next_migrate_makes_nothing(site):
	frappe, _state = site
	module.apply_po_email_template()
	frappe.get_doc.reset_mock()
	assert module.apply_po_email_template() == []
	frappe.get_doc.assert_not_called()


def test_a_template_a_user_made_first_is_not_replaced(site):
	_frappe, state = site
	state["docs"][("Email Template", NAME)] = {"subject": "Our own subject"}
	assert module.apply_po_email_template() == ["set Purchase Order default_email_template"]
	assert state["docs"][("Email Template", NAME)] == {"subject": "Our own subject"}


def test_a_default_email_template_a_user_chose_in_customize_form_is_left_alone(site):
	_frappe, state = site
	chosen = {"value": "Our own PO email"}
	state["docs"][("Property Setter", SETTER)] = chosen
	assert module.apply_po_email_template() == [f"made {NAME}"]
	assert state["docs"][("Property Setter", SETTER)] is chosen


def test_a_template_and_setter_a_user_removed_after_the_first_run_stay_removed(site):
	frappe, state = site
	module.apply_po_email_template()
	del state["docs"][("Email Template", NAME)]
	del state["docs"][("Property Setter", SETTER)]
	frappe.get_doc.reset_mock()
	assert module.apply_po_email_template() == []
	assert state["docs"] == {}
	frappe.get_doc.assert_not_called()
