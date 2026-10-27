# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.www import parts_diagram as page


@pytest.fixture
def frappe():
	with (
		mock.patch.object(page, "frappe") as frappe,
		mock.patch.object(page, "_", side_effect=lambda text: text),
	):
		frappe.DoesNotExistError = LookupError
		frappe.form_dict = {"finished_good": "GT85", "drawing": "GT85-B"}
		yield frappe


def test_a_finished_good_the_shop_shows_no_drawing_of_is_not_found(frappe):
	with mock.patch.object(page.shop, "shop_view", return_value=None), pytest.raises(LookupError):
		page.get_context(SimpleNamespace())
	frappe.form_dict = {}
	with pytest.raises(LookupError):
		page.get_context(SimpleNamespace())


def test_the_page_is_the_drawing_asked_for_under_the_shop_and_the_finished_good(frappe):
	view = {"name": "GT85-B", "finished_good_name": "GT85 Treadmill"}
	with mock.patch.object(page.shop, "shop_view", return_value=view) as shop_view:
		context = page.get_context(SimpleNamespace())
	shop_view.assert_called_once_with("GT85", "GT85-B")
	assert context.view is view and context.no_cache == 1
	assert [parent["title"] for parent in context.parents] == ["Home", "All Products", "GT85 Treadmill"]
	assert context.parents[2]["route"] == context.parts_url == page.shop.parts_url("GT85")
