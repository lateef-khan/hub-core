# License: MIT

from unittest import mock

import pytest

from hub_erp.service import issue_type_tree as module


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_default.return_value = None
		frappe.db.exists.return_value = False
		yield frappe


def test_the_root_group_is_made_once(site):
	assert module.seed_issue_type_root() == ["All Issue Types"]

	site.get_doc.assert_called_once_with({"doctype": "Issue Type", "name": "All Issue Types", "is_group": 1})
	site.get_doc.return_value.insert.assert_called_once_with(ignore_permissions=True)
	site.db.set_default.assert_called_once_with(module.SEEDED, "1")


def test_a_site_that_was_seeded_is_left_as_its_staff_made_it(site):
	site.db.get_default.return_value = "1"

	assert module.seed_issue_type_root() == []
	site.get_doc.assert_not_called()


def test_a_root_that_is_there_is_not_made_again(site):
	site.db.exists.return_value = True

	assert module.seed_issue_type_root() == []
	site.get_doc.assert_not_called()
