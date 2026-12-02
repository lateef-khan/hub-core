# License: MIT
"""The finish of a Pick List in the pack flow: submit the list, make its Delivery Note(s) with the ERP's own
`create_delivery`, put the tracking on them, submit them. The expected order and the tracking on the notes come from
the task's spec; the ERP (`create_delivery`, `Document.submit`) is the fake at the edge."""

import sys
from unittest import mock

import pytest

from hub_erp.shipping import finish as module
from hub_erp.shipping import scan


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class ErpnextRefusal(Exception):
	"""Stands in for `frappe.ValidationError`, which the ERP raises when its own check says no."""


class Row(dict):
	__getattr__ = dict.get

	def __setattr__(self, key, value):
		self[key] = value


class Doc:
	"""A document of the fake site: `submit` is logged with the fields it holds then, `save` with what the finish
	marked on a Delivery Note and the stock units scanned on its lines."""

	def __init__(self, log, doctype, name, items=(), **fields):
		self.log, self.doctype, self.name, self.fields, self.items = log, doctype, name, fields, list(items)

	def save(self):
		marks = {
			key: value
			for key, value in self.fields.items()
			if key in ("ship_queue_hand_over", "ship_queue_scan")
		}
		self.log.append(("save", self.doctype, self.name, marks, [row.scanned_qty for row in self.items]))

	def get(self, fieldname):
		return self.fields.get(fieldname)

	def set(self, fieldname, value):
		self.fields[fieldname] = value

	def submit(self):
		fields = {key: value for key, value in self.fields.items() if key in ("lr_no", "transporter")}
		self.log.append(("submit", self.doctype, self.name, fields))


class Site:
	"""One open Pick List `STO-PICK-1` and the Delivery Notes the ERP makes from it."""

	def __init__(self, frappe, log):
		self.frappe, self.log = frappe, log
		self.made = ["MAT-DN-1"]
		# What a made note holds.
		self.note_items = [Row(item_code="BOLT", so_detail="SO-1-line-1", stock_qty=4, scanned_qty=0)]
		# The types of the points of a made note's lines.
		self.types = {"Ship"}
		self.pick_list_fields = {"ship_queue_tracking_no": "TRACK-1", "ship_queue_transporter": "UPS"}
		self.notes_exist = False
		self.refuse_submit_of = None

	def create_delivery(self, name, target=None):
		self.log.append(("create_delivery", name, target))
		self.notes_exist = True

	def get_doc(self, doctype, name):
		fields = self.pick_list_fields if doctype == "Pick List" else {}
		items = self.note_items if doctype == "Delivery Note" else ()
		doc = Doc(self.log, doctype, name, items=items, **fields)
		if name == self.refuse_submit_of:
			doc.submit = mock.Mock(side_effect=ErpnextRefusal("Row 1 picked quantity is less than required."))
		return doc

	def get_all(self, doctype, filters=None, **kwargs):
		assert (doctype, filters["against_pick_list"]) == ("Delivery Note Item", "STO-PICK-1")
		return list(self.made) * 2 if self.notes_exist else []


@pytest.fixture
def site():
	frappe = mock.MagicMock()
	frappe.throw.side_effect = Refused
	frappe.ValidationError = ErpnextRefusal
	log = []
	fake = Site(frappe, log)
	frappe.get_doc.side_effect = fake.get_doc
	frappe.get_all.side_effect = fake.get_all
	frappe.db.get_value.side_effect = lambda doctype, filters, fieldname: filters["name"]
	frappe.has_permission.return_value = True
	pick_list = mock.MagicMock()
	pick_list.create_delivery.side_effect = fake.create_delivery
	with (
		mock.patch.object(module, "frappe", frappe),
		mock.patch.object(scan, "frappe", frappe),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "cint", side_effect=lambda value=0: int(value or 0)),
		mock.patch.object(module, "point_types", side_effect=lambda so_details: fake.types),
		mock.patch.object(module, "is_stock_item", side_effect=lambda code: code != "SERVICE"),
		mock.patch.dict(sys.modules, {"erpnext.stock.doctype.pick_list.pick_list": pick_list}),
	):
		fake.pick_list = pick_list
		yield fake


def submitted(site):
	return [entry for entry in site.log if entry[0] == "submit"]


def test_finish_submits_the_list_then_makes_the_note_then_submits_it_with_the_tracking(site):
	answer = module.finish_pick_list("STO-PICK-1")
	assert site.log == [
		("submit", "Pick List", "STO-PICK-1", {}),
		("create_delivery", "STO-PICK-1", "Delivery Note"),
		("submit", "Delivery Note", "MAT-DN-1", {"lr_no": "TRACK-1", "transporter": "UPS"}),
	]
	assert answer == {"pick_list": "STO-PICK-1", "delivery_notes": ["MAT-DN-1"], "hand_over": []}


def test_every_note_a_pick_list_makes_gets_the_tracking_and_is_submitted(site):
	# The ERP makes one note for each customer and address set of the list.
	site.made = ["MAT-DN-2", "MAT-DN-1"]
	answer = module.finish_pick_list("STO-PICK-1")
	assert [entry[2:] for entry in submitted(site)[1:]] == [
		("MAT-DN-1", {"lr_no": "TRACK-1", "transporter": "UPS"}),
		("MAT-DN-2", {"lr_no": "TRACK-1", "transporter": "UPS"}),
	]
	assert answer["delivery_notes"] == ["MAT-DN-1", "MAT-DN-2"]


def test_no_tracking_puts_no_number_on_the_note(site):
	site.pick_list_fields = {}
	module.finish_pick_list("STO-PICK-1", no_tracking="1")
	assert submitted(site)[-1] == ("submit", "Delivery Note", "MAT-DN-1", {})


def test_a_chosen_transporter_goes_on_the_note_also_with_no_tracking(site):
	site.pick_list_fields = {"ship_queue_transporter": "UPS"}
	module.finish_pick_list("STO-PICK-1", no_tracking=1)
	assert submitted(site)[-1] == ("submit", "Delivery Note", "MAT-DN-1", {"transporter": "UPS"})


def test_a_list_with_neither_tracking_nor_the_no_tracking_choice_is_refused_and_nothing_is_submitted(site):
	site.pick_list_fields = {"ship_queue_transporter": "UPS"}
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0] == "Scan the tracking number, or the No tracking code, first."
	assert site.log == []


def test_a_list_the_user_may_not_submit_is_refused_and_nothing_is_submitted(site):
	site.frappe.has_permission.side_effect = lambda doctype, ptype, doc=None, throw=False: (
		(_ for _ in ()).throw(Refused("no right")) if ptype == "submit" else True
	)
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.log == []


def test_ERPNext_s_refusal_to_submit_the_list_says_what_failed_and_that_nothing_was_submitted(site):
	site.refuse_submit_of = "STO-PICK-1"
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0] == (
		"Could not submit the Pick List: Row 1 picked quantity is less than required."
		"<br>Nothing was submitted. Fix it and finish again."
	)
	site.frappe.db.rollback.assert_called_once_with()
	assert site.log == []


def test_a_note_ERPNext_refuses_to_submit_undoes_the_list_and_says_which_note(site):
	site.refuse_submit_of = "MAT-DN-1"
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0].startswith("Could not submit Delivery Note MAT-DN-1: ")
	assert "Nothing was submitted." in site.frappe.throw.call_args.args[0]
	site.frappe.db.rollback.assert_called_once_with()


def test_a_failure_to_make_the_note_keeps_the_list_unsubmitted(site):
	site.pick_list.create_delivery.side_effect = ErpnextRefusal(
		"The customer must pay before the order ships."
	)
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0].startswith(
		"Could not make the Delivery Note: The customer must pay"
	)
	site.frappe.db.rollback.assert_called_once_with()


def test_a_list_that_makes_no_note_is_refused(site):
	site.made = []
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0].startswith("Could not make the Delivery Note: ")
	site.frappe.db.rollback.assert_called_once_with()


def test_a_note_for_a_pickup_point_is_not_submitted_but_left_for_hand_over(site):
	site.types = {"Pickup"}
	answer = module.finish_pick_list("STO-PICK-1", no_tracking=1)
	assert submitted(site) == [("submit", "Pick List", "STO-PICK-1", {})]
	assert answer == {"pick_list": "STO-PICK-1", "delivery_notes": ["MAT-DN-1"], "hand_over": ["MAT-DN-1"]}


def test_the_note_left_for_hand_over_is_marked_picked_and_packed(site):
	# The parts were scanned into the Pick List, so the note starts with every stock line scanned: Ready for pickup.
	site.types = {"Pickup"}
	module.finish_pick_list("STO-PICK-1", no_tracking=1)
	assert site.log[-1] == (
		"save",
		"Delivery Note",
		"MAT-DN-1",
		{"ship_queue_hand_over": 1, "ship_queue_scan": 1},
		[4],
	)


def test_a_list_for_the_ship_queue_is_still_submitted_with_its_note(site):
	answer = module.finish_pick_list("STO-PICK-1")
	assert len(submitted(site)) == 2
	assert answer["hand_over"] == []


def test_a_note_that_mixes_a_pickup_point_with_another_point_is_refused_and_nothing_is_submitted(site):
	site.types = {"Pickup", "Ship"}
	with pytest.raises(Refused):
		module.finish_pick_list("STO-PICK-1")
	assert site.frappe.throw.call_args.args[0] == (
		"Could not keep Delivery Note MAT-DN-1 for hand-over: it has lines of a Pickup point and of another point. "
		"Make one Pick List per point.<br>Nothing was submitted. Fix it and finish again."
	)
	site.frappe.db.rollback.assert_called_once_with()
