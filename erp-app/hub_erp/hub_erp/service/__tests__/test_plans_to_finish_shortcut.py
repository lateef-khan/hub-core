# License: MIT

import json
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.patches import add_plans_to_finish_shortcut as module

LAYOUT = [
	{"id": "shortcut6", "type": "shortcut", "data": {"shortcut_name": "Installed base", "col": 4}},
	{"id": "shortcut7", "type": "shortcut", "data": {"shortcut_name": "RMAs", "col": 4}},
]


def workspace(links=("Serial No", "RMA")):
	doc = mock.MagicMock()
	doc.shortcuts = [SimpleNamespace(link_to=link) for link in links]
	doc.content = json.dumps(LAYOUT)
	return doc


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = True
		yield frappe


def test_a_workspace_without_the_shortcut_gets_it_after_installed_base(site):
	doc = workspace()
	site.get_doc.return_value = doc
	module.execute()
	[(table, row)] = [call.args for call in doc.append.call_args_list]
	assert (table, row["label"], row["link_to"]) == ("shortcuts", "Plans to finish", "Warranty Coverage")
	assert json.loads(row["stats_filter"]) == [
		["Warranty Coverage", "docstatus", "=", 0],
		["Warranty Coverage", "serial_no", "is", "not set"],
	]
	names = [block["data"]["shortcut_name"] for block in json.loads(doc.content)]
	assert names == ["Installed base", "Plans to finish", "RMAs"]
	doc.save.assert_called_once_with(ignore_permissions=True)


def test_a_workspace_with_a_coverage_shortcut_is_left_alone(site):
	doc = workspace(links=("Warranty Coverage",))
	site.get_doc.return_value = doc
	module.execute()
	doc.save.assert_not_called()


def test_a_site_that_deleted_the_workspace_is_not_given_one(site):
	site.db.exists.return_value = False
	module.execute()
	site.get_doc.assert_not_called()


def test_a_layout_the_company_arranged_without_installed_base_keeps_its_blocks():
	layout = [LAYOUT[1]]
	assert (
		module.with_block(layout, "Plans to finish", "Installed base", "shortcut-plans-to-finish") == layout
	)
