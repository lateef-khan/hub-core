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


class Lookup:
	"""The Serial No search of a site: what Frappe's `get_list` is asked, and the rows it gives back."""

	def __init__(
		self, search_fields="item_code,item_name,customer", valid=("item_code", "item_name", "customer")
	):
		self.rows = [("T85-1", "T85", "T85 Treadmill", "Jane")]
		self.asked = None
		self.search_fields = search_fields
		self.valid = valid

	def get_list(self, doctype, **kwargs):
		self.asked = {"doctype": doctype, **kwargs}
		return self.rows


@pytest.fixture
def lookup(request):
	lookup = Lookup(**getattr(request, "param", {}))
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_list.side_effect = lookup.get_list
		meta = frappe.get_meta.return_value
		meta.search_fields = lookup.search_fields
		meta.has_field.side_effect = lambda name: name in lookup.valid
		yield lookup


def find(txt, start=0, page_len=10, filters=None, **more):
	return module.serial_no_query("Serial No", txt, "name", start, page_len, filters or {}, **more)


def test_a_serial_is_found_by_the_start_of_its_number_in_name_order(lookup):
	find("T85-")

	assert lookup.asked["filters"] == [["Serial No", "name", "like", "T85-%"]]
	assert lookup.asked["order_by"] == "name asc"


def test_the_rows_show_the_model_and_the_customer_under_the_number(lookup):
	assert find("T85") == [("T85-1", "T85", "T85 Treadmill", "Jane")]
	assert lookup.asked["fields"] == ["name", "item_code", "item_name", "customer"]
	assert lookup.asked["as_list"] is True


def test_the_page_the_caller_asked_for_is_the_page_asked(lookup):
	find("T85", start=20, page_len=5)

	assert (lookup.asked["limit_start"], lookup.asked["limit_page_length"]) == (20, 5)


def test_the_filters_of_the_caller_stay_with_the_start_of_the_number(lookup):
	find("T85", filters={"customer": "Jane"})

	assert lookup.asked["filters"] == [
		["Serial No", "customer", "=", "Jane"],
		["Serial No", "name", "like", "T85%"],
	]


def test_a_filter_list_of_the_caller_stays_too(lookup):
	find("T85", filters=[["Serial No", "item_code", "in", ["T85", "E35"]]])

	assert lookup.asked["filters"] == [
		["Serial No", "item_code", "in", ["T85", "E35"]],
		["Serial No", "name", "like", "T85%"],
	]


def test_a_percent_sign_typed_is_not_a_wildcard_that_makes_a_scan(lookup):
	find("%58")

	assert lookup.asked["filters"] == [["Serial No", "name", "like", "58%"]]


def test_spaces_around_what_is_typed_do_not_count(lookup):
	find("  T85 ")

	assert lookup.asked["filters"] == [["Serial No", "name", "like", "T85%"]]


def test_user_permissions_are_skipped_only_for_a_link_field_marked_to_skip_them(lookup):
	with mock.patch.object(module, "validate_ignore_user_permissions", return_value=True) as validate:
		find("T85", ignore_user_permissions=True, reference_doctype="Issue", link_fieldname="serial_no")

	validate.assert_called_once_with("Issue", "serial_no", "Serial No")
	assert lookup.asked["ignore_user_permissions"] is True
	assert lookup.asked["reference_doctype"] == "Issue"


def test_a_call_that_names_no_link_field_keeps_the_user_permissions(lookup):
	with mock.patch.object(module, "validate_ignore_user_permissions", return_value=True):
		find("", page_len=100000, ignore_user_permissions=True)

	assert lookup.asked["ignore_user_permissions"] is False


def test_a_doctype_other_than_serial_no_is_refused(lookup):
	module.frappe.throw.side_effect = PermissionError

	with pytest.raises(PermissionError):
		module.serial_no_query("Customer", "", "name", 0, 10, {})

	assert lookup.asked is None


def test_the_rows_are_dicts_when_the_caller_asks_for_dicts(lookup):
	find("T85", as_dict=True)

	assert lookup.asked["as_list"] is False


@pytest.mark.parametrize(
	"lookup", [{"search_fields": "item_code, name, gone_field", "valid": ("item_code",)}], indirect=True
)
def test_a_search_field_the_site_took_out_or_does_not_have_is_not_asked_for(lookup):
	find("T85")

	assert lookup.asked["fields"] == ["name", "item_code"]
