# License: MIT

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.patches import remove_my_visits as module

LAYOUT = [
	{"id": "header", "type": "header", "data": {"text": "My work", "col": 12}},
	{"id": "list1", "type": "quick_list", "data": {"quick_list_name": "My open cases", "col": 6}},
	{"id": "list2", "type": "quick_list", "data": {"quick_list_name": "My visits", "col": 6}},
]


def workspace(lists=("My open cases", "My visits"), layout=LAYOUT):
	doc = mock.MagicMock()
	doc.quick_lists = [SimpleNamespace(label=label) for label in lists]
	doc.content = json.dumps(layout)
	return doc


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = True
		yield frappe


def test_the_page_record_is_deleted_and_a_site_that_never_had_it_is_not_an_error(site):
	with mock.patch.object(module, "remove_sidebar_row"), mock.patch.object(module, "remove_quick_list"):
		module.execute()

	site.delete_doc.assert_called_once_with(
		"Page", "my-visits", force=True, ignore_permissions=True, ignore_missing=True
	)


def test_the_my_visits_quick_list_goes_and_the_one_that_is_left_takes_the_row(site):
	doc = workspace()
	site.get_doc.return_value = doc

	module.remove_quick_list()

	assert [row.label for row in doc.set.call_args.args[1]] == ["My open cases"]
	blocks = json.loads(doc.content)
	assert [block["data"].get("quick_list_name") for block in blocks if block["type"] == "quick_list"] == [
		"My open cases"
	]
	assert [block["data"]["col"] for block in blocks if block["type"] == "quick_list"] == [12]
	doc.save.assert_called_once_with(ignore_permissions=True)


def test_a_workspace_without_the_quick_list_is_left_alone(site):
	doc = workspace(lists=("My open cases",), layout=LAYOUT[:2])
	site.get_doc.return_value = doc

	module.remove_quick_list()

	doc.save.assert_not_called()


def test_a_site_that_deleted_the_workspace_is_not_given_one(site):
	site.db.exists.return_value = False

	module.remove_quick_list()

	site.get_doc.assert_not_called()


def test_the_sidebar_row_goes_from_the_site_layer_and_the_other_rows_stay(site):
	rows = [
		{"link_type": "DocType", "link_to": "RMA", "label": "RMA"},
		{"link_type": "Page", "link_to": "my-visits", "label": "My visits"},
		{"link_type": "Page", "link_to": "contractor-explorer", "label": "Contractor Explorer"},
	]
	sidebar = mock.MagicMock()
	sidebar.get_site_sidebar_layer.return_value = rows
	modules = {"frappe.desk.doctype.custom_sidebar.custom_sidebar": sidebar}

	with mock.patch.dict("sys.modules", modules):
		module.remove_sidebar_row()

	module_name, saved = sidebar.save_site_sidebar.call_args.args
	assert module_name == "Quality Management"
	assert [row["link_to"] for row in json.loads(saved)] == ["RMA", "contractor-explorer"]


def test_a_sidebar_without_the_row_is_not_saved(site):
	sidebar = mock.MagicMock()
	sidebar.get_site_sidebar_layer.return_value = [{"link_type": "DocType", "link_to": "RMA"}]
	modules = {"frappe.desk.doctype.custom_sidebar.custom_sidebar": sidebar}

	with mock.patch.dict("sys.modules", modules):
		module.remove_sidebar_row()

	sidebar.save_site_sidebar.assert_not_called()
