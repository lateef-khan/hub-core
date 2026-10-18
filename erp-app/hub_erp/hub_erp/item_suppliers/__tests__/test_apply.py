# License: MIT

from unittest import mock

import pytest

from hub_erp.item_suppliers import apply as module

ERPNEXT_SEARCH_FIELDS = "item_name,description,item_group,customer_code"


class Site:
	"""A site's Item search fields: the Item DocType's own, and a Property Setter once one is written."""

	def __init__(
		self,
		doctype_value=ERPNEXT_SEARCH_FIELDS,
		setter_value=None,
		apps=("frappe", "erpnext"),
		items=None,
		supplier_rows=(),
	):
		self.doctype_value = doctype_value
		self.setter_value = setter_value
		self.apps = list(apps)
		self.property_setter_writes = 0
		self.custom_fields = set()
		self.defaults = {}
		self.items = dict(items or {})
		self.supplier_rows = list(supplier_rows)
		self.item_writes = []

	def get_all(self, doctype, filters=None, fields=None, order_by=None):
		if doctype == "Item Supplier":
			return [{"parent": parent, "supplier_part_no": part_no} for parent, part_no in self.supplier_rows]
		return [{"name": name, "supplier_part_numbers": value} for name, value in self.items.items()]

	def set_value(self, doctype, name, field, value, update_modified=True):
		assert (doctype, field, update_modified) == ("Item", "supplier_part_numbers", False)
		self.items[name] = value
		self.item_writes.append(name)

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
		frappe.get_all.side_effect = site.get_all
		frappe.db.set_value.side_effect = site.set_value
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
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


def test_a_user_who_removes_the_field_from_the_search_fields_keeps_it_removed(site):
	module.apply_item_suppliers()
	site.setter_value = ERPNEXT_SEARCH_FIELDS
	module.apply_item_suppliers()
	assert site.setter_value == ERPNEXT_SEARCH_FIELDS
	assert site.property_setter_writes == 1


@pytest.mark.parametrize(
	"site",
	[{"items": {"P-1": None, "P-2": None}, "supplier_rows": [("P-1", "DY-123"), ("P-1", "X-9")]}],
	indirect=True,
)
def test_an_item_made_before_the_field_existed_gets_its_supplier_numbers(site):
	module.apply_item_suppliers()
	assert site.items == {"P-1": "DY-123, X-9", "P-2": None}
	assert site.item_writes == ["P-1"]


@pytest.mark.parametrize(
	"site",
	[{"items": {"P-1": None}, "supplier_rows": [("P-1", "DY-123")]}],
	indirect=True,
)
def test_a_second_run_fills_no_item(site):
	module.apply_item_suppliers()
	assert module.apply_item_suppliers() == []
	assert site.item_writes == ["P-1"]


@pytest.mark.parametrize("site", [{"items": {"P-1": "OLD-1"}}], indirect=True)
def test_an_item_whose_rows_are_gone_loses_its_old_numbers(site):
	module.apply_item_suppliers()
	assert site.items == {"P-1": ""}
