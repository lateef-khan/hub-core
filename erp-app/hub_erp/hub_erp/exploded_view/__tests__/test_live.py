# License: MIT
"""Checks of the Exploded View on a real ERP site, with the answers worked out by hand.

They need a bench, so they are skipped where the framework is not installed (the CI runs the other tests with
the framework mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.exploded_view.__tests__.test_live

Everything the tests make is rolled back at the end.
"""

import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: the framework is not installed")

from frappe.tests import IntegrationTestCase

from hub_erp.exploded_view import api, settings

COMPANY = "Test Company"
CALLOUT_FIELD = "xv_callout"


def make_item(code, **fields):
	if not frappe.db.exists("Item Group", "XV Parts"):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": "XV Parts", "parent_item_group": "All Item Groups"}
		).insert()
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": code,
			"item_group": "XV Parts",
			"stock_uom": "Nos",
			"is_stock_item": 0,
			**fields,
		}
	).insert()


def make_bom(item, lines, default=True):
	"""A submitted BOM. `lines` are `(item_code, qty, callout number)`."""
	bom = frappe.get_doc(
		{
			"doctype": "BOM",
			"item": item,
			"company": COMPANY,
			"quantity": 1,
			"is_default": int(default),
			"items": [
				{"item_code": code, "qty": qty, "rate": 1, CALLOUT_FIELD: number}
				for code, qty, number in lines
			],
		}
	).insert()
	bom.submit()
	return bom


def make_view(title, item, **values):
	return frappe.get_doc(
		{
			"doctype": "Exploded View",
			"title": title,
			"item": item,
			"page_width": 842,
			"page_height": 595,
			"hotspots": [],
			**values,
		}
	).insert()


def box(number, x=10, anchors=None):
	return {"callout_number": number, "x": x, "y": 20, "w": 30, "h": 12.5, "anchors": anchors}


def make_user(email, *roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "XV",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert()
	frappe.clear_cache(user=email)


class TestExplodedViewLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Custom Field", {"dt": "BOM Item", "fieldname": CALLOUT_FIELD}):
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"dt": "BOM Item",
					"fieldname": CALLOUT_FIELD,
					"label": "XV Callout",
					"fieldtype": "Data",
				}
			).insert()
		for code in ("XV-BOLT", "XV-NUT", "XV-WASHER", "XV-SCREW", "XV-M1", "XV-M2"):
			make_item(code)
		# The drawing shows 7 (a bolt), 8 (a nut and a washer under one callout) and 95 (a screw, drawn twice).
		cls.bom = make_bom(
			"XV-M1",
			[
				("XV-BOLT", 2, "7"),
				("XV-NUT", 4, "8"),
				("XV-WASHER", 4, "8"),
				("XV-SCREW", 1, "95"),
				("XV-NUT", 1, ""),
			],
		).name
		cls.other_bom = make_bom("XV-M2", [("XV-BOLT", 1, "7")]).name
		doc = frappe.get_doc(settings.SETTINGS)
		doc.callout_field = CALLOUT_FIELD
		doc.save()

	def test_each_hotspot_gets_the_bom_lines_that_carry_its_number(self):
		make_view(
			"XV-1",
			"XV-M1",
			bom=self.bom,
			hotspots=[box("7"), box("8", x=50), box("95", x=70), box("95", x=90), box("12", x=110)],
		)
		found = api.get_view("XV-1")
		by_x = {spot["x"]: [line["item_code"] for line in spot["lines"]] for spot in found["hotspots"]}
		assert by_x == {
			10: ["XV-BOLT"],
			50: ["XV-NUT", "XV-WASHER"],
			70: ["XV-SCREW"],
			90: ["XV-SCREW"],
			110: [],
		}
		assert [spot["callout_number"] for spot in found["hotspots"]] == ["7", "8", "95", "95", "12"]
		assert found["hotspots"][4]["lines"] == []
		assert found["bom"] == self.bom and found["callout_field"] == CALLOUT_FIELD

	def test_the_view_lists_every_bom_number_even_one_no_hotspot_has(self):
		make_view("XV-1B", "XV-M1", bom=self.bom, hotspots=[box("7")])
		callouts = api.get_view("XV-1B")["callouts"]
		assert sorted(callouts) == ["7", "8", "95"]
		assert [line["item_code"] for line in callouts["8"]] == ["XV-NUT", "XV-WASHER"]

	def test_a_line_keeps_its_item_quantity_and_unit(self):
		make_view("XV-2", "XV-M1", bom=self.bom, hotspots=[box("8")])
		first = api.get_view("XV-2")["hotspots"][0]["lines"][0]
		assert (first["item_code"], first["qty"], first["uom"]) == ("XV-NUT", 4, "Nos")
		assert (first["stock_qty"], first["stock_uom"]) == (4, "Nos")

	def test_a_view_with_no_bom_reads_the_default_bom_of_its_item(self):
		make_view("XV-3", "XV-M2", hotspots=[box("7")])
		found = api.get_view("XV-3")
		assert found["bom"] == self.other_bom
		assert [line["item_code"] for line in found["hotspots"][0]["lines"]] == ["XV-BOLT"]

	def test_the_page_size_and_the_box_are_saved_in_points(self):
		make_view("XV-4", "XV-M1", bom=self.bom, hotspots=[box("7", anchors="[[100.5, 200]]")])
		found = api.get_view("XV-4")
		assert (found["page_width"], found["page_height"]) == (842, 595)
		spot = found["hotspots"][0]
		assert (spot["x"], spot["y"], spot["w"], spot["h"]) == (10, 20, 30, 12.5)
		assert spot["anchors"] == [[100.5, 200]]

	def test_with_no_field_in_the_settings_no_hotspot_has_a_line(self):
		make_view("XV-5", "XV-M1", bom=self.bom, hotspots=[box("7")])
		doc = frappe.get_doc(settings.SETTINGS)
		doc.callout_field = ""
		doc.save()
		try:
			assert api.get_view("XV-5")["hotspots"][0]["lines"] == []
		finally:
			doc.callout_field = CALLOUT_FIELD
			doc.save()

	def test_the_setting_takes_a_text_field_of_bom_item_and_nothing_else(self):
		doc = frappe.get_doc(settings.SETTINGS)
		doc.callout_field = "qty"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		assert {CALLOUT_FIELD, "item_name"} <= {choice["value"] for choice in settings.choices()}

	def test_a_title_is_used_once(self):
		make_view("XV-6", "XV-M1")
		with self.assertRaises(frappe.DuplicateEntryError):
			make_view("XV-6", "XV-M2")

	def test_the_bom_must_be_the_items_own(self):
		with self.assertRaises(frappe.ValidationError):
			make_view("XV-7", "XV-M1", bom=self.other_bom)

	def test_hotspots_need_a_box_and_a_page(self):
		with self.assertRaises(frappe.ValidationError):
			make_view("XV-8", "XV-M1", hotspots=[{**box("7"), "w": 0}])
		with self.assertRaises(frappe.ValidationError):
			make_view("XV-9", "XV-M1", page_width=0, hotspots=[box("7")])

	def test_the_item_form_lists_its_exploded_views(self):
		make_view("XV-12", "XV-M2")
		make_view("XV-13", "XV-M2")
		dashboard = frappe.get_meta("Item").get_dashboard_data()
		assert "Exploded View" in [name for group in dashboard.transactions for name in group["items"]]
		field = dashboard.non_standard_fieldnames["Exploded View"]
		found = frappe.get_all("Exploded View", filters={field: "XV-M2", "title": ["in", ["XV-12", "XV-13"]]})
		assert len(found) == 2

	def test_staff_who_read_boms_may_read_a_view_and_others_may_not(self):
		make_view("XV-14", "XV-M1", bom=self.bom, hotspots=[box("7")])
		make_user("xv-maker@example.com", "Manufacturing User")
		make_user("xv-nobody@example.com", "Sales User")
		try:
			frappe.set_user("xv-maker@example.com")
			assert api.get_view("XV-14")["hotspots"][0]["lines"]
			# Sales User may read the view but not the BOM (bom.json), so it gets nothing.
			frappe.set_user("xv-nobody@example.com")
			with self.assertRaises(frappe.PermissionError):
				api.get_view("XV-14")
			frappe.set_user("Guest")
			with self.assertRaises(frappe.PermissionError):
				api.get_view("XV-14")
		finally:
			frappe.set_user("Administrator")

	def test_get_view_is_not_open_to_guests(self):
		assert api.get_view in frappe.whitelisted
		assert api.get_view not in frappe.guest_methods
