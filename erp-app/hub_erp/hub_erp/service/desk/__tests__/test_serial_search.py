# License: MIT

from unittest import mock

import pytest

from hub_erp.service.desk import serial_search as module


class Site:
	"""A site's Serial No search fields: the DocType's own, and a Property Setter once one is written."""

	def __init__(self, doctype_value="item_code", setter_value=None, doctype_exists=True):
		self.doctype_value = doctype_value
		self.setter_value = setter_value
		self.doctype_exists = doctype_exists
		self.writes = 0
		self.defaults = {}

	def get_value(self, doctype, name, field):
		return self.setter_value if doctype == "Property Setter" else self.doctype_value

	def ensure_document(self, doctype, name, values):
		assert (doctype, name, values["doc_type"], values["property"]) == (
			"Property Setter",
			"Serial No-main-search_fields",
			"Serial No",
			"search_fields",
		)
		self.setter_value = values["value"]
		self.writes += 1


@pytest.fixture
def site(request):
	site = Site(**getattr(request, "param", {}))
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "ensure_document", side_effect=site.ensure_document),
	):
		frappe.db.get_value.side_effect = site.get_value
		frappe.db.exists.return_value = site.doctype_exists
		frappe.db.get_default.side_effect = site.defaults.get
		frappe.db.set_default.side_effect = site.defaults.__setitem__
		yield site


def test_the_model_and_the_customer_are_added_to_the_search_fields_the_site_has(site):
	assert module.apply_serial_search() is True
	assert site.setter_value == "item_code,item_name,customer"


@pytest.mark.parametrize("site", [{"setter_value": "item_code, warehouse"}], indirect=True)
def test_a_field_a_company_added_stays(site):
	module.apply_serial_search()
	assert site.setter_value == "item_code,warehouse,item_name,customer"


def test_a_second_run_changes_nothing_so_a_field_a_user_removed_stays_removed(site):
	module.apply_serial_search()
	site.setter_value = "item_code"

	assert module.apply_serial_search() is False
	assert site.setter_value == "item_code"
	assert site.writes == 1


@pytest.mark.parametrize("site", [{"doctype_value": "item_code,item_name,customer"}], indirect=True)
def test_a_site_that_has_them_all_is_not_written(site):
	assert module.apply_serial_search() is False
	assert site.writes == 0


@pytest.mark.parametrize("site", [{"doctype_exists": False}], indirect=True)
def test_a_site_without_the_serial_no_doctype_is_left_alone(site):
	assert module.apply_serial_search() is False
	assert site.writes == 0
