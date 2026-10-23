# License: MIT

from unittest import mock

from hub_erp.shop import search_index as module


def run_twice():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make_property_setter") as setter,
	):
		defaults = {}
		frappe.db.get_default.side_effect = defaults.get
		frappe.db.set_default.side_effect = defaults.__setitem__
		return module.apply_shop_search_index(), module.apply_shop_search_index(), setter


def test_website_item_is_left_out_of_the_search_index():
	_, _, setter = run_twice()
	setter.assert_called_once_with(
		"Website Item", None, "index_web_pages_for_search", 0, "Check", for_doctype=True
	)


def test_a_second_run_writes_nothing():
	first, second, _ = run_twice()
	assert first == ["website item search index"]
	assert second == []
