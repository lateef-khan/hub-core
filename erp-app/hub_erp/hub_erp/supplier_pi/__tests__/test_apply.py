# License: MIT

from unittest import mock

import pytest

from hub_erp.supplier_pi import apply as module


@pytest.fixture
def site():
	site = mock.Mock(defaults={}, setters={})

	def ensure_document(doctype, name, values):
		assert doctype == "Property Setter"
		site.setters[name] = values
		return "created"

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "ensure_document", side_effect=ensure_document),
		mock.patch.object(module, "apply_custom_fields") as custom_fields,
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext"]
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
		site.settings = {"auto_insert_price_list_rate_if_missing": 1}
		frappe.db.get_single_value.side_effect = lambda doctype, field: site.settings[field]
		frappe.db.set_single_value.side_effect = lambda doctype, field, value: site.settings.update(
			{field: value}
		)
		site.frappe = frappe
		site.custom_fields = custom_fields
		yield site


def test_the_first_run_opens_the_part_number_field_of_the_lines(site):
	module.apply_supplier_pi()
	assert {(s["field_name"], s["property"], s["value"]) for s in site.setters.values()} == {
		("supplier_part_no", "hidden", "0"),
		("supplier_part_no", "read_only", "0"),
		("supplier_part_no", "in_list_view", "1"),
	}
	assert {s["doc_type"] for s in site.setters.values()} == {"Supplier Quotation Item"}


def test_a_later_run_leaves_a_setter_the_user_removed_or_changed_alone(site):
	module.apply_supplier_pi()
	site.setters.clear()
	assert module.apply_supplier_pi() == []
	assert site.setters == {}


def test_the_custom_fields_are_made_on_every_run(site):
	module.apply_supplier_pi()
	module.apply_supplier_pi()
	assert site.custom_fields.call_count == 2


def test_a_site_without_erpnext_is_left_alone(site):
	site.frappe.get_installed_apps.return_value = ["frappe"]
	assert module.apply_supplier_pi() == []
	site.custom_fields.assert_not_called()


def test_the_first_run_switches_the_automatic_item_price_off_and_a_later_run_leaves_it_as_the_user_set_it(
	site,
):
	module.apply_supplier_pi()
	assert site.settings["auto_insert_price_list_rate_if_missing"] == 0
	site.settings["auto_insert_price_list_rate_if_missing"] = 1
	module.apply_supplier_pi()
	assert site.settings["auto_insert_price_list_rate_if_missing"] == 1
