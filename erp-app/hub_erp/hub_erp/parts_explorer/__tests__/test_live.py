# License: MIT
"""Checks of the Parts Explorer on a real ERPNext site, with numbers worked out by hand.

They need a bench, so they are skipped where Frappe is not installed (the CI runs the other tests with
Frappe mocked). On a bench or a test site (`erp-app/test-site/test-site.sh`):

    bench --site <site> run-tests --module hub_erp.parts_explorer.__tests__.test_live

Everything the tests make is rolled back at the end.
"""

import json
import unittest
from unittest import mock

try:
	import frappe
except ImportError:
	frappe = None

if frappe is None or isinstance(frappe, mock.MagicMock):
	raise unittest.SkipTest("needs a bench: Frappe is not installed")

from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from hub_erp.parts_explorer import api, boms, compare, rows
from hub_erp.parts_explorer.types.filters import Filters

COMPANY = "Test Company"
SHELF = "Stores - TC"
TOP = "All Warehouses - TC"


def make_group(name, parent):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": name, "parent_item_group": parent}
		).insert()


def make_item(code, group, name=None, **fields):
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": code,
			"item_name": name or code,
			"item_group": group,
			"stock_uom": "Nos",
			"is_stock_item": 1,
			**fields,
		}
	).insert()


def receive(code, qty):
	frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": COMPANY,
			"items": [{"item_code": code, "t_warehouse": SHELF, "qty": qty, "basic_rate": 1}],
		}
	).insert().submit()


def sell(code, qty, deliver):
	"""A submitted Sales Order of `qty`, of which `deliver` is delivered by a submitted Delivery Note."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	order = frappe.get_doc(
		{
			"doctype": "Sales Order",
			"customer": "PX Customer",
			"company": COMPANY,
			"delivery_date": add_days(nowdate(), 7),
			"items": [{"item_code": code, "qty": qty, "rate": 10, "warehouse": SHELF}],
		}
	).insert()
	order.submit()
	if deliver:
		note = make_delivery_note(order.name)
		note.items[0].qty = deliver
		note.insert().submit()


def order_from_supplier(code, qty, receive_qty=0, submit=True):
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	order = frappe.get_doc(
		{
			"doctype": "Purchase Order",
			"supplier": "PX Supplier",
			"company": COMPANY,
			"schedule_date": add_days(nowdate(), 7),
			"items": [{"item_code": code, "qty": qty, "rate": 1, "warehouse": SHELF}],
		}
	).insert()
	if not submit:
		return
	order.submit()
	if receive_qty:
		receipt = make_purchase_receipt(order.name)
		receipt.items[0].qty = receive_qty
		receipt.insert().submit()


def make_bom(item, lines, created=None):
	"""A submitted BOM. `lines` are `(item_code, qty)` or `(item_code, qty, sub-BOM)`."""
	bom = frappe.get_doc(
		{
			"doctype": "BOM",
			"item": item,
			"company": COMPANY,
			"quantity": 1,
			"items": [
				{
					"item_code": line[0],
					"qty": line[1],
					"rate": 1,
					**({"bom_no": line[2]} if len(line) > 2 else {}),
				}
				for line in lines
			],
		}
	).insert()
	bom.submit()
	if created:
		frappe.db.set_value("BOM", bom.name, "creation", created, update_modified=False)
	return bom


class TestPartsExplorerLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Customer", "PX Customer"):
			frappe.get_doc({"doctype": "Customer", "customer_name": "PX Customer"}).insert()
		if not frappe.db.exists("Supplier", "PX Supplier"):
			frappe.get_doc({"doctype": "Supplier", "supplier_name": "PX Supplier"}).insert()
		make_group("PX Spare Parts", "All Item Groups")
		make_group("PX Fasteners", "PX Spare Parts")
		make_group("PX Machines", "All Item Groups")
		make_item("PX-BOLT", "PX Fasteners", "Bolt M8", allow_alternative_item=1)
		make_item("PX-BOLT-SS", "PX Fasteners", "Bolt M8 steel", allow_alternative_item=1)
		make_item("PX-NUT", "PX Fasteners", "Nut M8")
		make_item("PX-SUB", "PX Spare Parts", "Motor assembly")
		make_item("PX-OLD", "PX Fasteners", "Old washer", disabled=1)
		make_item("PX-M1", "PX Machines", "Machine One", is_stock_item=0)
		make_item("PX-M2", "PX Machines", "Machine Two", is_stock_item=0)

		# BOLT: 10 in. A Sales Order of 6, 2 delivered: 8 on the shelf, 4 still promised.
		# A Purchase Order of 25, 5 received: 13 on the shelf, 20 still on order.
		receive("PX-BOLT", 10)
		sell("PX-BOLT", 6, deliver=2)
		order_from_supplier("PX-BOLT", 25, receive_qty=5)
		# NUT: 3 in. A Sales Order of 5, 1 delivered: 2 on the shelf, 4 promised. A Purchase Order of 7
		# is on order, and a draft of 100 is not counted.
		receive("PX-NUT", 3)
		sell("PX-NUT", 5, deliver=1)
		order_from_supplier("PX-NUT", 7)
		order_from_supplier("PX-NUT", 100, submit=False)

		frappe.get_doc(
			{
				"doctype": "Item Alternative",
				"item_code": "PX-BOLT",
				"alternative_item_code": "PX-BOLT-SS",
				"two_way": 1,
			}
		).insert()

		cls.sub_bom = make_bom("PX-SUB", [("PX-NUT", 2), ("PX-BOLT", 3)]).name
		cls.m1_bom = make_bom("PX-M1", [("PX-BOLT", 4), ("PX-NUT", 4), ("PX-SUB", 2, cls.sub_bom)]).name

	def rows_for(self, **filters):
		return rows.build(Filters(warehouse=SHELF, **filters), [])

	def by_item(self, found):
		return {row.item_code: row for row in found}

	def test_stock_columns_of_a_part_delivered_in_part(self):
		bolt = self.by_item(self.rows_for(bom=self.m1_bom))["PX-BOLT"]
		# Stock 10 - 2 delivered + 5 received = 13. Reserved 6 - 2 = 4. Back Order max(0, 4 - 13) = 0.
		# Available 13 - 4 = 9. On Order 25 - 5 = 20.
		assert (bolt.stock, bolt.reserved, bolt.back_order, bolt.available, bolt.on_order) == (
			13,
			4,
			0,
			9,
			20,
		)

	def test_back_order_and_negative_available_when_stock_cannot_fill_the_orders(self):
		nut = self.by_item(self.rows_for(bom=self.m1_bom))["PX-NUT"]
		# Stock 3 - 1 = 2. Reserved 5 - 1 = 4. Back Order 4 - 2 = 2. Available 2 - 4 = -2.
		# On Order 7: the draft Purchase Order of 100 is not counted.
		assert (nut.stock, nut.reserved, nut.back_order, nut.available, nut.on_order) == (2, 4, 2, -2, 7)

	def test_the_bom_lists_its_lines_with_the_sub_bom_opened_and_the_quantity_multiplied_down(self):
		found = self.rows_for(bom=self.m1_bom)
		assert [(row.item_code, row.indent, row.qty) for row in found] == [
			("PX-BOLT", 0, 4),
			("PX-NUT", 0, 4),
			("PX-SUB", 0, 2),
			("PX-NUT", 1, 4),  # 2 motor assemblies x 2 nuts
			("PX-BOLT", 1, 6),  # 2 motor assemblies x 3 bolts
		]

	def test_item_group_keeps_the_lines_of_its_sub_groups_and_the_rows_above_a_match(self):
		found = self.rows_for(bom=self.m1_bom, item_group="PX Fasteners")
		# PX-SUB is a Spare Parts item, not a fastener, but its fasteners match, so it stays as their parent.
		assert [row.item_code for row in found] == ["PX-BOLT", "PX-NUT", "PX-SUB", "PX-NUT", "PX-BOLT"]
		found = self.rows_for(bom=self.m1_bom, item_group="PX Machines")
		assert found == []

	def test_alternatives_are_counted_in_both_directions_of_a_two_way_pair(self):
		found = self.by_item(self.rows_for(bom=self.m1_bom, search="bolt"))
		assert found["PX-BOLT"].alternatives == 1
		steel = self.by_item(self.rows_for(item_group="PX Fasteners", search="steel"))["PX-BOLT-SS"]
		assert steel.alternatives == 1

	def test_without_a_bom_the_matching_items_are_listed_and_a_machine_opens_to_its_default_bom(self):
		found = self.by_item(self.rows_for(item_group="PX Machines"))
		assert set(found) == {"PX-M1", "PX-M2"}
		assert found["PX-M1"].kind == "machine" and found["PX-M1"].bom == self.m1_bom
		assert found["PX-M2"].kind == "item"

	def test_disabled_items_show_only_when_asked(self):
		assert "PX-OLD" not in self.by_item(self.rows_for(item_group="PX Fasteners"))
		assert self.by_item(self.rows_for(item_group="PX Fasteners", show_disabled=True))[
			"PX-OLD"
		].status == ("Disabled")

	def test_on_demand_sends_a_placeholder_and_children_gives_the_rows_under_it(self):
		top = rows.build(Filters(warehouse=SHELF, item_group="PX Machines"), [], on_demand=True)
		assert [(row.kind, row.item_code) for row in top] == [
			("machine", "PX-M1"),
			("placeholder", ""),
			("item", "PX-M2"),
		]
		machine = top[0].to_dict()
		below = rows.children(machine, Filters(warehouse=SHELF), [])
		assert [(row.kind, row.item_code, row.indent) for row in below] == [
			("line", "PX-BOLT", 1),
			("placeholder", "", 2),  # PX-BOLT has an alternative
			("line", "PX-NUT", 1),
			("line", "PX-SUB", 1),
			("placeholder", "", 2),  # PX-SUB has a sub-BOM
		]
		bolt = next(row for row in below if row.item_code == "PX-BOLT")
		alternatives = rows.children(bolt.to_dict(), Filters(warehouse=SHELF), [])
		assert [(row.kind, row.item_code, row.indent) for row in alternatives] == [
			("alternative", "PX-BOLT-SS", 2)
		]
		sub = next(row for row in below if row.item_code == "PX-SUB")
		inside = rows.children(sub.to_dict(), Filters(warehouse=SHELF), [])
		assert [(row.item_code, row.qty) for row in inside if row.kind == "line"] == [
			("PX-NUT", 4),
			("PX-BOLT", 6),
		]

	def test_a_user_who_may_not_read_boms_gets_nothing_from_the_calls(self):
		# Sales User can read Items but not BOMs (bom.json).
		email = "px-sales@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "PX",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert()
		frappe.set_user(email)
		try:
			with self.assertRaises(frappe.PermissionError):
				api.get_rows({"item_group": "PX Machines"})
			with self.assertRaises(frappe.PermissionError):
				api.get_children({"key": "item:PX-M1", "kind": "machine", "item_code": "PX-M1"})
			with self.assertRaises(frappe.PermissionError):
				api.search_boms("BOM", "", "name", 0, 20)
		finally:
			frappe.set_user("Administrator")

	def test_the_api_takes_the_filters_as_json_text_like_the_browser_sends_them(self):
		found = api.get_rows(json.dumps({"bom": self.m1_bom, "warehouse": SHELF}))
		assert [(row["item_code"], row["indent"]) for row in found][:3] == [
			("PX-BOLT", 0),
			("PX-NUT", 0),
			("PX-SUB", 0),
		]

	def test_a_filter_added_by_another_app_keeps_the_lines_it_matches(self):
		class Only:
			fieldname = "only_qty"
			label = "Only qty"
			fieldtype = "Float"

			def matches(self, line, value):
				return line["qty"] == float(value)

		found = rows.build(Filters(bom=self.m1_bom, warehouse=SHELF, extra={"only_qty": 2}), [Only()])
		assert [(row.item_code, row.qty) for row in found if row.indent == 0] == [("PX-SUB", 2)]


class TestBomVersionsLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make_group("PX Machines", "All Item Groups")
		make_item("PX-V-PART", "PX Machines", is_stock_item=0)
		make_item("PX-V", "PX Machines", "Versioned Machine", is_stock_item=0)
		first = make_bom("PX-V", [("PX-V-PART", 1)], created="2026-01-10 09:00:00")
		second = make_bom("PX-V", [("PX-V-PART", 2)], created="2026-03-02 09:00:00")
		first.reload().cancel()
		amended = frappe.copy_doc(first)
		amended.docstatus = 0
		amended.amended_from = first.name
		amended.insert()
		amended.submit()
		frappe.db.set_value("BOM", amended.name, "creation", "2026-05-05 09:00:00", update_modified=False)
		cls.names = (first.name, second.name, amended.name)

	def test_an_amended_bom_is_named_after_the_one_it_amends_and_sorts_by_created(self):
		first, second, amended = self.names
		assert (first, second, amended) == ("BOM-PX-V-001", "BOM-PX-V-002", "BOM-PX-V-001-1")
		found = boms.search_boms("PX-V", 0, 20, {"item": "PX-V"})
		# Newest Created first: the amendment (made in May) is above 002 (March). 001 is cancelled.
		assert [(name, label.split(" · ")[1:3]) for name, label in found] == [
			(amended, ["v001 (amended 1)", "2026-05-05"]),
			(second, ["v002", "2026-03-02"]),
		]

	def test_a_cancelled_bom_is_found_when_asked_for(self):
		found = boms.search_boms("", 0, 20, {"item": "PX-V", "docstatus": 2})
		assert [(name, label.split(" · ")[1:]) for name, label in found] == [
			(self.names[0], ["v001", "2026-01-10", "Cancelled"])
		]

	def test_a_date_finds_the_boms_made_in_that_month(self):
		assert [name for name, _ in boms.search_boms("2026-03", 0, 20, {"item": "PX-V"})] == [self.names[1]]
		assert [name for name, _ in boms.search_boms("versioned 2026-05", 0, 20, None)] == [self.names[2]]


class TestBomCompareLive(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make_group("PX Machines", "All Item Groups")
		make_group("PX Fasteners", "All Item Groups")
		make_item("PX-C-BOLT", "PX Fasteners", "Bolt M8")
		make_item("PX-C-NUT", "PX Fasteners", "Nut M8")
		make_item("PX-C-WASHER", "PX Fasteners", "Washer M8")
		make_item("PX-C-MOTOR", "PX Machines", "Motor")
		make_item("PX-C", "PX Machines", "Compared Machine", is_stock_item=0)
		receive("PX-C-WASHER", 200)
		# 001: 4 bolts, 2 nuts, 8 washers. 002: 6 bolts, 2 nuts, 1 motor. 003 is 002 made again.
		cls.first = make_bom(
			"PX-C", [("PX-C-BOLT", 4), ("PX-C-NUT", 2), ("PX-C-WASHER", 8)], created="2026-01-10 09:00:00"
		).name
		cls.second = make_bom(
			"PX-C", [("PX-C-BOLT", 6), ("PX-C-NUT", 2), ("PX-C-MOTOR", 1)], created="2026-03-02 09:00:00"
		).name
		cls.third = make_bom(
			"PX-C", [("PX-C-BOLT", 6), ("PX-C-NUT", 2), ("PX-C-MOTOR", 1)], created="2026-05-05 09:00:00"
		).name

	def compared(self, **filters):
		return rows.build_compare(
			Filters(bom=self.second, compare_with=self.first, warehouse=SHELF, **filters), []
		)

	def test_the_previous_version_is_the_item_s_bom_made_just_before(self):
		assert (self.first, self.second, self.third) == ("BOM-PX-C-001", "BOM-PX-C-002", "BOM-PX-C-003")
		assert compare.previous_version(self.third) == self.second
		assert compare.previous_version(self.second) == self.first
		assert compare.previous_version(self.first) == ""

	def test_the_previous_version_goes_by_created_not_by_the_number_in_the_name(self):
		# 001 made after 003: by Created, 003 now comes first and 002 is the one before 001.
		frappe.db.set_value("BOM", self.first, "creation", "2026-09-01 09:00:00", update_modified=False)
		try:
			assert compare.previous_version(self.first) == self.third
			assert compare.previous_version(self.second) == ""
		finally:
			frappe.db.set_value("BOM", self.first, "creation", "2026-01-10 09:00:00", update_modified=False)

	def test_the_added_removed_and_changed_lines_come_with_the_old_quantity(self):
		found = self.compared().rows
		assert [(row.item_code, row.change, row.qty) for row in found] == [
			("PX-C-MOTOR", "added", 1),
			("PX-C-WASHER", "removed", 8),
			("PX-C-BOLT", "changed", 6),
		]
		assert found[2].previous["qty"] == 4
		# The nut is the same in both, so it is left out. A removed line still shows its stock.
		assert found[1].stock == 200

	def test_the_lines_that_did_not_change_follow_when_asked_for(self):
		found = self.compared(show_unchanged=True).rows
		assert [(row.item_code, row.change) for row in found][-1] == ("PX-C-NUT", "")

	def test_two_boms_with_the_same_lines_differ_in_nothing(self):
		found = rows.build_compare(Filters(bom=self.third, compare_with=self.second), [])
		assert found.rows == []

	def test_the_report_puts_the_change_column_first_and_asks_nothing_of_a_plain_grid(self):
		from hub_erp.hub_erp.report.parts_explorer import parts_explorer

		columns, data, message = parts_explorer.execute(
			{"bom": self.second, "compare_with": self.first, "warehouse": SHELF}
		)
		assert columns[0]["fieldname"] == "change"
		assert [row["change"] for row in data] == ["added", "removed", "changed"]
		assert "<details>" in message  # the BOM's own costs differ
		columns, data, _message = parts_explorer.execute({"bom": self.second, "warehouse": SHELF})
		assert "change" not in [column["fieldname"] for column in columns]
		assert {row["change"] for row in data} == {""}

	def test_a_user_who_may_not_read_boms_cannot_ask_for_the_previous_version(self):
		email = "px-sales@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": "PX",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales User"}],
				}
			).insert()
		frappe.set_user(email)
		try:
			with self.assertRaises(frappe.PermissionError):
				api.previous_bom(self.second)
		finally:
			frappe.set_user("Administrator")
