# License: MIT
"""The finish of a Pick List in the pack flow: submit the list, make its Delivery Note(s) with ERPNext's own
`create_delivery`, put the tracking on them, submit them. The expected order and the tracking on the notes come from
the task's spec; ERPNext (`create_delivery`, `Document.submit`) is the fake at the edge."""

import sys
from unittest import mock

import pytest

from hub_erp.shipping import finish as module
from hub_erp.shipping import scan


class Refused(Exception):
	"""Stands in for the error `frappe.throw` raises."""


class ErpnextRefusal(Exception):
	"""Stands in for `frappe.ValidationError`, which ERPNext raises when its own check says no."""


class Doc:
	"""A document of the fake site: `submit` is logged with the fields it holds then."""

	def __init__(self, log, doctype, name, **fields):
		self.log, self.doctype, self.name, self.fields = log, doctype, name, fields

	def get(self, fieldname):
		return self.fields.get(fieldname)

	def set(self, fieldname, value):
		self.fields[fieldname] = value

	def submit(self):
		fields = {key: value for key, value in self.fields.items() if key in ("lr_no", "transporter")}
		self.log.append(("submit", self.doctype, self.name, fields))


class Site:
	"""One open Pick List `STO-PICK-1` and the Delivery Notes ERPNext makes from it."""

	def __init__(self, frappe, log):
		self.frappe, self.log = frappe, log
		self.made = ["MAT-DN-1"]
		self.pick_list_fields = {"ship_queue_tracking_no": "TRACK-1", "ship_queue_transporter": "UPS"}
		self.notes_exist = False
		self.refuse_submit_of = None

	def create_delivery(self, name, target=None):
		self.log.append(("create_delivery", name, target))
		self.notes_exist = True

	def get_doc(self, doctype, name):
		doc = Doc(self.log, doctype, name, **(self.pick_list_fields if doctype == "Pick List" else {}))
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
	assert answer == {"pick_list": "STO-PICK-1", "delivery_notes": ["MAT-DN-1"]}


def test_every_note_a_pick_list_makes_gets_the_tracking_and_is_submitted(site):
	# ERPNext makes one note for each customer and address set of the list.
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
