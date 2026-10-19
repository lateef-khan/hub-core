# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import settings as module


@pytest.fixture
def site():
	"""A site where nobody has saved the purchasing settings: no `tabSingles` rows, an empty table, an empty role."""
	with mock.patch.object(module, "frappe") as frappe:
		frappe.throw.side_effect = Exception("thrown")
		frappe.db.get_value.side_effect = _singles_read({})
		frappe.db.get_single_value.return_value = None
		frappe.db.exists.side_effect = lambda doctype, *_: doctype in ("Stock Entry Type", "Role")
		yield frappe


def _singles_read(stored: dict):
	"""Reads `tabSingles` like the site does: the table has no `creation` column to order by."""

	def get_value(doctype, filters, fieldname, order_by="creation"):
		if doctype == "Singles" and order_by:
			raise RuntimeError("Unknown column 'creation' in 'ORDER BY'")
		return filters["field"] if filters["field"] in stored else None

	return get_value


def written(site):
	return {call.args[1]: call.args[2] for call in site.db.set_single_value.call_args_list}


def test_a_fresh_site_gets_every_default(site):
	assert module.apply_defaults() == [
		"usage_months",
		"cover_months",
		"add_lead_time_demand",
		"pi_price_tolerance",
		"usage_stock_entry_types",
		"reminder_role",
	]
	assert written(site) == {
		"usage_months": 6,
		"cover_months": 6,
		"add_lead_time_demand": 0,
		"pi_price_tolerance": 5,
		"reminder_role": "Purchase User",
	}
	assert site.get_doc.call_args.args[0]["stock_entry_type"] == "Material Issue"


def test_a_value_a_user_saved_is_never_overwritten(site):
	"""A saved 0 is a stored row, so the tolerance default of 5 stays out."""
	site.db.get_value.side_effect = _singles_read(
		{"usage_months": 3, "cover_months": 2, "add_lead_time_demand": 1, "pi_price_tolerance": 0}
	)
	site.db.get_single_value.return_value = "Stock Manager"
	site.db.exists.side_effect = lambda doctype, *_: True
	assert module.apply_defaults() == []
	site.db.set_single_value.assert_not_called()
	site.get_doc.assert_not_called()


def test_a_table_the_user_emptied_of_one_row_but_kept_another_is_left_alone(site):
	site.db.exists.side_effect = lambda doctype, *_: doctype == "Usage Stock Entry Type"
	assert "usage_stock_entry_types" not in module.apply_defaults()
	site.get_doc.assert_not_called()


def test_a_default_whose_record_is_missing_waits_for_the_next_run(site):
	site.db.exists.side_effect = lambda *_: False
	assert module.apply_defaults() == [
		"usage_months",
		"cover_months",
		"add_lead_time_demand",
		"pi_price_tolerance",
	]


@pytest.mark.parametrize(
	"values",
	[{"usage_months": 0}, {"cover_months": -1}, {"cover_months": None}, {"pi_price_tolerance": -0.1}],
)
def test_months_must_be_above_zero_and_the_tolerance_not_below(site, values):
	values = {"usage_months": 6, "cover_months": 6, "pi_price_tolerance": 5, **values}
	with pytest.raises(Exception, match="thrown"):
		module.validate_buying_settings(_buying_settings(values))


def test_a_tolerance_of_zero_is_allowed(site):
	values = {"usage_months": 6, "cover_months": 1, "pi_price_tolerance": 0}
	module.validate_buying_settings(_buying_settings(values))
	site.throw.assert_not_called()


def test_buying_settings_without_the_purchasing_fields_yet_saves(site):
	module.validate_buying_settings(_buying_settings({}, has_fields=False))
	site.throw.assert_not_called()


def _buying_settings(values: dict, has_fields: bool = True) -> SimpleNamespace:
	return SimpleNamespace(get=values.get, meta=SimpleNamespace(has_field=lambda _: has_fields))
