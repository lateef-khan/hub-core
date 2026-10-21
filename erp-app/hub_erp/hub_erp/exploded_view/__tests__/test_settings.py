# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.exploded_view import settings as module


def field(fieldname, fieldtype, label=None):
	return SimpleNamespace(fieldname=fieldname, fieldtype=fieldtype, label=label)


@pytest.fixture
def frappe():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.throw.side_effect = ValueError
		frappe.get_meta.return_value.fields = [
			field("dyaco_no", "Data", "Dyaco No"),
			field("qty", "Float"),
			field("section", "Section Break"),
			field("note", "Small Text"),
			field("source", "Select", "Source"),
			field("count", "Int"),
		]
		yield frappe


def test_the_callout_field_is_the_saved_name_with_no_spaces_around_it(frappe):
	frappe.db.get_single_value.return_value = " dyaco_no "
	assert module.callout_field() == "dyaco_no"
	frappe.db.get_single_value.assert_called_once_with("Exploded View Settings", "callout_field")


def test_a_site_that_has_chosen_none_gets_a_blank(frappe):
	frappe.db.get_single_value.return_value = None
	assert module.callout_field() == ""


def test_the_choices_are_the_bom_item_fields_that_hold_text_or_a_whole_number(frappe):
	assert [choice["value"] for choice in module.choices()] == ["dyaco_no", "note", "source", "count"]


def test_a_choice_shows_the_label_and_the_fieldname(frappe):
	assert module.choices()[0] == {"label": "Dyaco No (dyaco_no)", "value": "dyaco_no"}
	assert module.choices()[1]["label"] == "note (note)"


@pytest.mark.parametrize("name", ["dyaco_no", "count", ""])
def test_a_text_or_number_field_or_none_is_allowed(frappe, name):
	module.check_field(name)


@pytest.mark.parametrize("name", ["qty", "section", "no_such_field"])
def test_any_other_field_is_refused(frappe, name):
	with pytest.raises(ValueError):
		module.check_field(name)
