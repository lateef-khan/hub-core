# License: MIT

from unittest import mock

from hub_erp.shop import indexes as module


def run(existing=()):
	"""The module on a database that has these (table, index) pairs; adding an index adds it."""
	have = set(existing)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.has_index.side_effect = lambda table, name: (table, name) in have
		frappe.db.add_index.side_effect = lambda doctype, fields, name: have.add((f"tab{doctype}", name))
		return module.apply_shop_indexes(), frappe.db.add_index


def test_both_indexes_are_made_on_a_site_that_has_neither():
	made, add_index = run()

	assert len(made) == 2
	assert add_index.call_count == 2


def test_an_index_that_is_there_is_left_alone():
	made, add_index = run({("tabWebsite Item", "shop_list_index"), ("tabBOM Item", "shop_bom_parts_index")})

	assert made == []
	add_index.assert_not_called()
