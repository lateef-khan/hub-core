# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.exploded_view import api
from hub_erp.exploded_view import view as module


class Record(SimpleNamespace):
	"""A document or a child row: attributes, and the framework's `get`."""

	def get(self, key, default=None):
		return getattr(self, key, default)

	def check_permission(self, permission):
		self.checked = permission


def hotspot(number, anchors=None):
	return Record(name=f"hs-{number}", callout_number=number, x=1, y=2, w=3, h=4, anchors=anchors)


def view_doc(**values):
	return Record(
		**{
			"name": "GT85",
			"title": "GT85",
			"item": "GT85",
			"bom": "BOM-GT85-001",
			"drawing": "/files/gt85.pdf",
			"page_width": 842,
			"page_height": 595,
			"hotspots": [hotspot("7"), hotspot("8", anchors="[[1, 2]]")],
			**values,
		}
	)


@pytest.fixture
def site():
	"""A site whose setting names `dyaco_no`; set `site.view` and `site.lines`."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_default_bom") as default_bom,
		mock.patch.object(module.settings, "callout_field", return_value="dyaco_no"),
	):
		frappe.get_meta.return_value.has_field.return_value = True
		frappe.throw.side_effect = ValueError
		site = SimpleNamespace(frappe=frappe, default_bom=default_bom)
		site.view = view_doc()
		frappe.get_doc.side_effect = lambda doctype, name: site.view
		frappe.get_all.side_effect = lambda *args, **kwargs: site.lines
		site.lines = [
			{
				"name": "l1",
				"idx": 1,
				"item_code": "BOLT",
				"item_name": "Bolt",
				"qty": 2,
				"uom": "Nos",
				"bom_no": None,
				"dyaco_no": "7",
			}
		]
		yield site


def test_a_hotspot_comes_with_the_bom_lines_that_carry_its_number(site):
	found = module.read_view("GT85")
	assert [spot["callout_number"] for spot in found["hotspots"]] == ["7", "8"]
	assert [line["item_code"] for line in found["hotspots"][0]["lines"]] == ["BOLT"]
	assert found["hotspots"][1]["lines"] == []


def test_a_view_comes_with_its_drawing_page_and_the_setting(site):
	found = module.read_view("GT85")
	assert found["drawing"] == "/files/gt85.pdf"
	assert (found["page_width"], found["page_height"]) == (842, 595)
	assert found["callout_field"] == "dyaco_no" and found["bom"] == "BOM-GT85-001"


def test_a_view_comes_with_the_turn_that_stands_its_page_upright(site):
	site.view.import_turn = 90
	assert module.read_view("GT85")["turn"] == 90


def test_a_turn_a_person_chose_wins_over_the_import_and_stays_when_it_is_zero(site):
	site.view.import_turn = 90
	site.view.turn = "270"
	assert module.read_view("GT85")["turn"] == 270
	site.view.turn = "0"
	assert module.read_view("GT85")["turn"] == 0


def test_a_view_the_import_has_not_read_is_not_turned(site):
	assert module.read_view("GT85")["turn"] == 0


def test_the_view_lists_every_bom_number_with_its_lines_even_one_no_hotspot_has(site):
	site.lines.append({"name": "l2", "idx": 2, "item_code": "NUT", "item_name": "Nut", "dyaco_no": " 9 "})
	site.lines.append({"name": "l3", "idx": 3, "item_code": "WASHER", "item_name": "Washer", "dyaco_no": ""})
	found = module.read_view("GT85")
	assert sorted(found["callouts"]) == ["7", "9"]
	assert [line["item_code"] for line in found["callouts"]["9"]] == ["NUT"]
	assert [line["item_code"] for line in found["hotspots"][0]["lines"]] == ["BOLT"]


def test_without_a_setting_the_view_lists_no_bom_numbers(site):
	with mock.patch.object(module.settings, "callout_field", return_value=""):
		assert module.read_view("GT85")["callouts"] == {}


def test_anchors_typed_as_text_come_as_data(site):
	found = module.read_view("GT85")
	assert found["hotspots"][1]["anchors"] == [[1, 2]]
	assert found["hotspots"][0]["anchors"] is None


def test_the_user_must_be_allowed_to_read_the_view_and_its_bom(site):
	module.read_view("GT85")
	assert site.view.checked == "read"
	site.frappe.has_permission.assert_called_once_with("BOM", "read", doc="BOM-GT85-001", throw=True)


def test_a_view_with_no_bom_reads_the_default_bom_of_its_item(site):
	site.view.bom = ""
	site.default_bom.return_value = "BOM-GT85-002"
	assert module.read_view("GT85")["bom"] == "BOM-GT85-002"
	site.default_bom.assert_called_once_with("GT85")
	site.frappe.get_all.assert_called_once()
	assert site.frappe.get_all.call_args.kwargs["filters"] == {"parent": "BOM-GT85-002", "parenttype": "BOM"}


def test_an_item_with_no_default_bom_gives_hotspots_with_no_lines(site):
	site.view.bom = ""
	site.default_bom.return_value = None
	found = module.read_view("GT85")
	assert found["bom"] == "" and [spot["lines"] for spot in found["hotspots"]] == [[], []]
	site.frappe.get_all.assert_not_called()


def test_without_a_setting_no_bom_line_is_read(site):
	with mock.patch.object(module.settings, "callout_field", return_value=""):
		found = module.read_view("GT85")
	assert found["callout_field"] == "" and found["hotspots"][0]["lines"] == []
	site.frappe.get_all.assert_not_called()


def test_a_setting_that_names_a_missing_field_is_refused(site):
	site.frappe.get_meta.return_value.has_field.return_value = False
	with pytest.raises(ValueError):
		module.read_view("GT85")


def test_the_line_query_asks_for_the_callout_field_among_the_fields_the_viewer_needs(site):
	module.read_view("GT85")
	kwargs = site.frappe.get_all.call_args.kwargs
	assert "dyaco_no" in kwargs["fields"] and "item_code" in kwargs["fields"]
	assert kwargs["parent_doctype"] == "BOM"


def test_the_api_call_gives_what_read_view_gives():
	with mock.patch.object(api.view, "read_view", return_value={"title": "GT85"}) as read:
		assert api.get_view("GT85") == {"title": "GT85"}
	read.assert_called_once_with("GT85")


def test_the_shop_joins_a_view_it_may_show_with_no_permission_test(site):
	found = module.join_view(site.view, check=False)
	assert [line["item_code"] for line in found["hotspots"][0]["lines"]] == ["BOLT"]
	site.frappe.has_permission.assert_not_called()
