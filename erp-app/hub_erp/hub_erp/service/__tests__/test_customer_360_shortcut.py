# License: MIT

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.patches import add_customer_360_shortcut as module

LAYOUT = [
	{"id": "header", "type": "header", "data": {"text": "Start here", "col": 12}},
	{"id": "shortcut1", "type": "shortcut", "data": {"shortcut_name": "Find a customer", "col": 4}},
	{"id": "shortcut2", "type": "shortcut", "data": {"shortcut_name": "New case", "col": 4}},
]


def workspace(shortcuts=("Find a customer", "New case"), layout=LAYOUT):
	rows = [SimpleNamespace(label=label, link_to=label) for label in shortcuts]
	doc = mock.MagicMock()
	doc.shortcuts = rows
	doc.content = json.dumps(layout)
	return doc


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = True
		yield frappe


def test_a_workspace_without_the_shortcut_gets_it_in_its_list_and_beside_find_a_customer(site):
	doc = workspace()
	site.get_doc.return_value = doc
	module.execute()
	doc.append.assert_called_once_with(
		"shortcuts", {"label": "Customer 360", "type": "Page", "link_to": "customer-360"}
	)
	blocks = json.loads(doc.content)
	assert [block["data"].get("shortcut_name") for block in blocks if block["type"] == "shortcut"] == [
		"Find a customer",
		"Customer 360",
		"New case",
	]
	assert blocks[2]["data"]["col"] == 4
	doc.save.assert_called_once_with(ignore_permissions=True)


def test_a_workspace_that_has_the_shortcut_is_left_alone(site):
	doc = workspace(shortcuts=("Customer 360",))
	doc.shortcuts[0].link_to = "customer-360"
	site.get_doc.return_value = doc
	module.execute()
	doc.save.assert_not_called()


def test_a_site_that_deleted_the_workspace_is_not_given_one(site):
	site.db.exists.return_value = False
	module.execute()
	site.get_doc.assert_not_called()


def test_a_layout_the_company_arranged_without_find_a_customer_keeps_its_blocks():
	layout = [LAYOUT[0], LAYOUT[2]]
	assert module.with_block(layout, "Customer 360", "Find a customer", "shortcut-customer-360") == layout
