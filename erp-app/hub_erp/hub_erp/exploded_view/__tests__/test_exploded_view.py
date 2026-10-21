# License: MIT

import importlib
import sys
import types
from unittest import mock

import pytest

MODULE = "hub_erp.hub_erp.doctype.exploded_view.exploded_view"


@pytest.fixture
def controller():
	"""The Exploded View controller on a plain `Document`, with `frappe.throw` raising so a test sees a refusal."""
	document = types.ModuleType("frappe.model.document")
	document.Document = type("Document", (), {})
	with mock.patch.dict(
		sys.modules, {"frappe.model": types.ModuleType("frappe.model"), "frappe.model.document": document}
	):
		sys.modules.pop(MODULE, None)
		module = importlib.import_module(MODULE)
		with mock.patch.object(module, "frappe") as frappe:
			frappe.throw.side_effect = ValueError
			module.frappe_mock = frappe
			yield module
	sys.modules.pop(MODULE, None)


def hotspot(**values):
	return types.SimpleNamespace(
		**{"idx": 1, "callout_number": "7", "w": 10, "h": 5, "anchors": None, **values}
	)


def view(controller, **values):
	doc = controller.ExplodedView()
	doc.__dict__.update(
		{
			"item": "GT85",
			"bom": None,
			"published": 0,
			"drawing_svg": None,
			"page_width": 842,
			"page_height": 595,
			"hotspots": [],
			**values,
		}
	)
	return doc


def test_a_view_with_a_page_and_a_good_hotspot_is_saved(controller):
	view(controller, hotspots=[hotspot()]).validate()


def test_the_callout_number_is_saved_without_the_spaces_around_it(controller):
	row = hotspot(callout_number=" 95 ")
	view(controller, hotspots=[row]).validate()
	assert row.callout_number == "95"


def test_a_callout_number_of_only_spaces_is_refused(controller):
	with pytest.raises(ValueError):
		view(controller, hotspots=[hotspot(callout_number="  ")]).validate()


@pytest.mark.parametrize("box", [{"w": 0}, {"h": 0}, {"w": None}, {"h": -1}])
def test_a_box_needs_a_width_and_a_height_above_zero(controller, box):
	with pytest.raises(ValueError):
		view(controller, hotspots=[hotspot(**box)]).validate()


@pytest.mark.parametrize("page", [{"page_width": 0}, {"page_height": None}])
def test_hotspots_need_the_page_size_they_are_in(controller, page):
	with pytest.raises(ValueError):
		view(controller, hotspots=[hotspot()], **page).validate()


def test_a_view_with_no_hotspots_needs_no_page_size(controller):
	view(controller, page_width=0, page_height=0).validate()


def test_anchors_typed_as_text_must_be_json(controller):
	view(controller, hotspots=[hotspot(anchors="[[1, 2], [3, 4]]")]).validate()
	with pytest.raises(ValueError):
		view(controller, hotspots=[hotspot(anchors="[[1, 2")]).validate()


def test_a_published_view_needs_its_svg_and_page_size(controller):
	with pytest.raises(ValueError):
		view(controller, published=1).validate()
	with pytest.raises(ValueError):
		view(controller, published=1, drawing_svg="/files/a.svg", page_width=0).validate()
	view(controller, published=1, drawing_svg="/files/a.svg").validate()


def test_the_bom_must_be_one_of_the_views_item(controller):
	controller.frappe_mock.db.get_value.return_value = ("F63", 1)
	with pytest.raises(ValueError):
		view(controller, bom="BOM-F63-001").validate()
	controller.frappe_mock.db.get_value.return_value = ("GT85", 1)
	view(controller, bom="BOM-GT85-001").validate()


def test_a_cancelled_bom_is_refused(controller):
	controller.frappe_mock.db.get_value.return_value = ("GT85", 2)
	with pytest.raises(ValueError):
		view(controller, bom="BOM-GT85-001").validate()


def test_no_bom_means_the_items_default_and_is_not_looked_up(controller):
	view(controller).validate()
	controller.frappe_mock.db.get_value.assert_not_called()
