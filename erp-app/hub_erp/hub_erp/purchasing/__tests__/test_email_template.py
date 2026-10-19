# License: MIT

from unittest import mock

import pytest

from hub_erp.purchasing import email_template as module

NAME = "Purchase Order to Supplier"


@pytest.fixture
def site():
	"""A site with the Email Templates and Buying Settings values the test gives it."""
	with mock.patch.object(module, "frappe") as frappe:
		state = {"templates": set(), "setting": None, "defaults": {}}
		frappe.db.get_default.side_effect = lambda key: state["defaults"].get(key)
		frappe.db.set_default.side_effect = lambda key, value: state["defaults"].__setitem__(key, value)
		frappe.db.exists.side_effect = lambda doctype, name: name in state["templates"]
		frappe.db.get_single_value.side_effect = lambda doctype, field: state["setting"]
		frappe.db.set_single_value.side_effect = lambda doctype, field, value: state.update(setting=value)
		frappe.get_doc.side_effect = lambda values: mock.Mock(
			insert=lambda: state["templates"].add(values["name"])
		)
		yield frappe, state


def test_a_new_site_gets_the_starting_template_and_the_setting_names_it(site):
	frappe, state = site
	assert module.apply_po_email_template() == [f"made {NAME}", "set po_email_template"]
	assert NAME in state["templates"]
	assert state["setting"] == NAME
	values = frappe.get_doc.call_args.args[0]
	assert values["reference_doctype"] == "Purchase Order"
	assert "{{ name }}" in values["subject"]
	assert "{{ supplier_name }}" in values["response"]


def test_the_next_migrate_makes_nothing_and_leaves_a_users_edits_alone(site):
	frappe, _state = site
	module.apply_po_email_template()
	frappe.get_doc.reset_mock()
	frappe.db.set_single_value.reset_mock()
	assert module.apply_po_email_template() == []
	frappe.get_doc.assert_not_called()
	frappe.db.set_single_value.assert_not_called()


def test_a_template_a_user_made_first_is_not_replaced(site):
	frappe, state = site
	state["templates"].add(NAME)
	assert module.apply_po_email_template() == ["set po_email_template"]
	frappe.get_doc.assert_not_called()


def test_a_setting_that_names_another_template_is_left_alone(site):
	_frappe, state = site
	state["setting"] = "Our own PO email"
	assert module.apply_po_email_template() == [f"made {NAME}"]
	assert state["setting"] == "Our own PO email"


def test_a_template_and_setting_a_user_removed_after_the_first_run_stay_removed(site):
	frappe, state = site
	module.apply_po_email_template()
	state["templates"].discard(NAME)
	state["setting"] = None
	frappe.get_doc.reset_mock()
	frappe.db.set_single_value.reset_mock()
	assert module.apply_po_email_template() == []
	assert NAME not in state["templates"]
	assert state["setting"] is None
	frappe.get_doc.assert_not_called()
	frappe.db.set_single_value.assert_not_called()
