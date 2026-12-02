# License: MIT
"""The seams of the framework's Map view through an Address: `get_points` (the call the Map view's script makes), `check_row` (a
Map Settings row is saved), `sync_client_scripts` (Map Settings is saved) and `seed_row` (a module adds its DocType).

The Addresses are the lab's (section 5.1 of the maps design): their points are what Geoapify gave for their text."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.geolocation.geocoding import points as address_points
from hub_erp.maps import map_view

STADIUM = {"name": "Stadium-Shipping", "latitude": 40.0016458, "longitude": -83.0197374}
ZOO = {"name": "Zoo-Shipping", "latitude": 40.1562, "longitude": -83.1179}
UNPLACED = {"name": "Nowhere-Shipping", "latitude": 0.0, "longitude": 0.0}

TASKS = [
	{"name": "TASK-1", "service_address": "Stadium-Shipping", "subject": "Visit: Ohio Stadium"},
	{"name": "TASK-2", "service_address": "Zoo-Shipping", "subject": ""},
	{"name": "TASK-3", "service_address": "Nowhere-Shipping", "subject": "Visit: nowhere"},
	{"name": "TASK-4", "service_address": None, "subject": "Phone call"},
]


class Doc(dict):
	"""A framework record as the module reads it: `doc.field` and `doc.get("field")`."""

	__getattr__ = dict.get


def field(fieldname, fieldtype, options=""):
	return SimpleNamespace(fieldname=fieldname, fieldtype=fieldtype, options=options)


class Site:
	def __init__(self):
		self.rows = [
			SimpleNamespace(document_type="Task", address_field="service_address", label_field="subject")
		]
		self.readable = {"TASK-1", "TASK-2", "TASK-3", "TASK-4"}
		self.scripts = {}
		self.deleted = []
		self.fields = {
			"Task": [
				field("service_address", "Link", "Address"),
				field("subject", "Data"),
				field("customer", "Link", "Customer"),
			]
		}


@pytest.fixture
def site():
	fake = Site()
	frappe = mock.MagicMock()
	frappe.parse_json.side_effect = lambda value: value
	frappe.throw.side_effect = lambda message, *a, **kw: (_ for _ in ()).throw(ValueError(message))
	frappe.get_cached_doc.side_effect = lambda doctype: Doc(map_doctypes=fake.rows)

	def get_list(doctype, filters, fields, limit_page_length):
		names = filters["name"][1]
		return [
			Doc({key: task[key] for key in fields})
			for task in TASKS
			if task["name"] in names and task["name"] in fake.readable
		]

	def get_all(doctype, filters=None, fields=None, pluck=None, **kw):
		if doctype == "Address":
			return [Doc(a) for a in (STADIUM, ZOO, UNPLACED) if a["name"] in filters["name"][1]]
		if doctype == "Client Script":
			return [name for name in fake.scripts if name.startswith(filters["name"][1].rstrip("%"))]
		return []

	frappe.get_list.side_effect = get_list
	frappe.get_all.side_effect = get_all
	frappe.get_meta.side_effect = lambda doctype: SimpleNamespace(
		get_field=lambda name: next((f for f in fake.fields.get(doctype, []) if f.fieldname == name), None)
	)
	frappe.db.exists.side_effect = lambda doctype, name: name in fake.scripts
	frappe.delete_doc.side_effect = lambda doctype, name, **kw: (
		fake.deleted.append(name),
		fake.scripts.pop(name),
	)

	def get_doc(values, name=None):
		if isinstance(values, dict):
			doc = mock.MagicMock()
			doc.insert.side_effect = lambda **kw: fake.scripts.update({values["name"]: dict(values)})
			return doc
		doc = mock.MagicMock()
		doc.save.side_effect = lambda **kw: fake.scripts[name].update(script=doc.script, enabled=doc.enabled)
		return doc

	frappe.get_doc.side_effect = get_doc
	with mock.patch.object(map_view, "frappe", frappe), mock.patch.object(address_points, "frappe", frappe):
		fake.frappe = frappe
		yield fake


def test_each_record_gets_the_point_of_its_address_and_its_label(site):
	points = map_view.get_points("Task", ["TASK-1", "TASK-2", "TASK-3", "TASK-4"])

	assert points == [
		{"name": "TASK-1", "label": "Visit: Ohio Stadium", "latitude": 40.0016458, "longitude": -83.0197374},
		{"name": "TASK-2", "label": "TASK-2", "latitude": 40.1562, "longitude": -83.1179},
	]


def test_a_record_the_user_cannot_read_has_no_point(site):
	site.readable = {"TASK-2"}

	points = map_view.get_points("Task", ["TASK-1", "TASK-2"])

	assert [point["name"] for point in points] == ["TASK-2"]


def test_a_user_who_cannot_read_addresses_gets_no_points(site):
	site.frappe.has_permission.side_effect = lambda doctype, ptype: doctype != "Address"

	points = map_view.get_points("Task", ["TASK-1", "TASK-2"])

	assert points == []


def test_a_doctype_that_is_not_in_map_settings_is_refused(site):
	with pytest.raises(ValueError, match="Customer"):
		map_view.get_points("Customer", ["CUST-1"])


def test_a_row_whose_address_field_is_no_link_to_address_is_refused(site):
	with pytest.raises(ValueError, match="customer"):
		map_view.check_row(SimpleNamespace(document_type="Task", address_field="customer", label_field=""))


def test_a_row_whose_label_field_the_doctype_lacks_is_refused(site):
	with pytest.raises(ValueError, match="title"):
		map_view.check_row(
			SimpleNamespace(document_type="Task", address_field="service_address", label_field="title")
		)


def test_each_row_gets_a_list_client_script_that_calls_the_shared_map(site):
	map_view.sync_client_scripts(site.rows)

	script = site.scripts["Hub Core Map: Task"]
	assert script["dt"] == "Task"
	assert script["view"] == "List"
	assert script["enabled"] == 1
	assert 'hub_erp.maps.address_map_view("Task");' in script["script"]


def test_a_row_taken_out_takes_its_client_script_with_it(site):
	site.scripts = {"Hub Core Map: Task": {}, "Hub Core Map: Issue": {}}

	map_view.sync_client_scripts(site.rows)

	assert site.deleted == ["Hub Core Map: Issue"]
	assert "Hub Core Map: Task" in site.scripts


def test_a_module_seeds_its_row_once(site):
	rows = list(site.rows)
	settings = mock.MagicMock()
	settings.get.side_effect = lambda field: rows
	site.frappe.get_single.return_value = settings

	map_view.seed_row("Task", "service_address", "subject")

	settings.append.assert_not_called()

	rows.clear()
	map_view.seed_row("Task", "service_address", "subject")

	settings.append.assert_called_once_with(
		"map_doctypes",
		{"document_type": "Task", "address_field": "service_address", "label_field": "subject"},
	)
	settings.save.assert_called_once()
