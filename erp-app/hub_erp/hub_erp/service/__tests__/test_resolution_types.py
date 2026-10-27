# License: MIT

from unittest import mock

import pytest

from hub_erp.service import resolution_types as module


@pytest.fixture
def site():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_default.return_value = None
		frappe.db.exists.return_value = False
		yield frappe


def made(site):
	return [call.args[0]["resolution_type"] for call in site.get_doc.call_args_list]


def test_the_starting_types_are_made_once(site):
	assert module.seed_resolution_types() == list(module.STARTING_TYPES)
	assert made(site) == list(module.STARTING_TYPES)
	site.db.set_default.assert_called_once_with(module.SEEDED, "1")


def test_a_site_that_was_seeded_is_left_as_its_staff_made_it(site):
	site.db.get_default.return_value = "1"
	assert module.seed_resolution_types() == []
	site.get_doc.assert_not_called()


def test_a_type_that_is_there_is_not_made_again(site):
	site.db.exists.side_effect = lambda doctype, name: name == "Reset or setting"
	assert "Reset or setting" not in module.seed_resolution_types()
