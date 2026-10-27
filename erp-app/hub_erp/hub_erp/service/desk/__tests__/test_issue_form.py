# License: MIT

from unittest import mock

from hub_erp.service.desk import issue_form as module


def run_twice(quick_entry=1, property_setter=False):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_property_setter") as setter,
	):
		defaults = {}
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		frappe.db.exists.side_effect = lambda doctype, _name: doctype == "DocType" or property_setter
		frappe.get_meta.return_value.quick_entry = quick_entry
		return module.apply_full_issue_form(), module.apply_full_issue_form(), setter


def test_quick_entry_is_turned_off_for_issue():
	first, _, setter = run_twice()
	assert first is True
	setter.assert_called_once_with("Issue", None, "quick_entry", 0, "Check", for_doctype=True)


def test_a_second_run_after_the_default_is_set_changes_nothing():
	_, second, setter = run_twice()
	assert second is False
	assert setter.call_count == 1


def test_a_site_with_its_own_property_setter_is_left_alone():
	first, second, setter = run_twice(property_setter=True)
	assert (first, second) == (False, False)
	setter.assert_not_called()
