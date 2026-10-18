# License: MIT

from unittest import mock

import pytest

from hub_erp.item_suppliers import apply as module

ERPNEXT_SEARCH_FIELDS = "item_name,description,item_group,customer_code"


class Site:
	"""A site's Item search fields: the Item DocType's own, and a Property Setter once one is written."""

	def __init__(self, doctype_value=ERPNEXT_SEARCH_FIELDS, setter_value=None, apps=("frappe", "erpnext")):
		self.doctype_value = doctype_value
		self.setter_value = setter_value
		self.apps = list(apps)
		self.property_setter_writes = 0
		self.custom_fields = set()

	def get_value(self, doctype, name, field):
		if doctype == "Property Setter":
			return self.setter_value
		return self.doctype_value

	def ensure_document(self, doctype, name, values):
		if doctype == "Property Setter":
			assert name == "Item-main-search_fields"
			self.setter_value = values["value"]
			self.property_setter_writes += 1
			return True
		first_time = name not in self.custom_fields
		self.custom_fields.add(name)
		return first_time or None


@pytest.fixture
def site(request):
	site = Site(**getattr(request, "param", {}))
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "ensure_document", side_effect=site.ensure_document),
	):
		frappe.get_installed_apps.return_value = site.apps
		frappe.db.get_value.side_effect = site.get_value
		yield site


def test_the_supplier_part_numbers_are_added_to_the_search_fields_ERPNext_has(site):
	module.apply_item_suppliers()
	assert site.setter_value == f"{ERPNEXT_SEARCH_FIELDS},supplier_part_numbers"


@pytest.mark.parametrize("site", [{"setter_value": "item_name, brand, item_group"}], indirect=True)
def test_a_search_field_a_user_added_stays(site):
	module.apply_item_suppliers()
	assert site.setter_value == "item_name, brand, item_group,supplier_part_numbers"


def test_a_second_run_writes_nothing(site):
	module.apply_item_suppliers()
	assert module.apply_item_suppliers() == []
	assert site.property_setter_writes == 1


@pytest.mark.parametrize("site", [{"setter_value": "item_name, supplier_part_numbers, brand"}], indirect=True)
def test_a_site_that_lists_the_field_already_is_left_as_it_is(site):
	module.apply_item_suppliers()
	assert site.property_setter_writes == 0


@pytest.mark.parametrize("site", [{"apps": ("frappe",)}], indirect=True)
def test_a_site_without_ERPNext_is_left_alone(site):
	assert module.apply_item_suppliers() == []
	assert site.property_setter_writes == 0
