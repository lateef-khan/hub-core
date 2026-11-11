# License: MIT
"""The finish of a Pick List in the pack flow (`public/js/pack_finish.js` calls it).

A Delivery Note pick sheet finishes by submitting the note. ERPNext's own Pick List finishes in three steps, so the
packer's one scan or click (the last part, the tracking, or the "No tracking" code) does all of them:

1. Submit the Pick List. ERPNext's own Scan Mode check stays the gate: it refuses a list with a part not picked.
2. Make the Delivery Note with ERPNext's own `create_delivery`, the same as Create > Delivery Note. It makes one
   draft note for each customer and address set of the list.
3. Put the tracking on each new note (Transport Receipt No, and the Transporter the packer chose on the list), and
   submit it. With "No tracking" the note gets no number. A note for a Pickup point is not submitted: the buyer has not
   collected it. It is marked for hand-over and as fully scanned (the parts were scanned into the list), so its work is
   Ready for pickup, and the Hand over action submits it (`actions.py`). A note with lines of a Pickup point and of
   another point is refused: make one Pick List per point.

All three run in one request, from server code, so Desk's "Permanently Submit?" question is not asked. If any step is
refused, the whole request is undone and the packer is told which step failed, in plain words, and that nothing was
submitted: no list is left submitted without its note, and no note without its tracking.
"""

import frappe
from frappe import _
from frappe.utils import cint

from hub_erp.shipping.fulfillment_points import point_types
from hub_erp.shipping.orders import HAND_OVER_FIELD, is_stock_item
from hub_erp.shipping.scan import (
	DELIVERY_NOTE,
	DELIVERY_NOTE_ITEM,
	PICK_LIST,
	SCAN_FLAG,
	SCANNED_FIELD,
	TRACKING_FIELDS,
	TRANSPORTER_FIELDS,
	require_open_sheet,
)
from hub_erp.shipping.stage import PICKUP


@frappe.whitelist()
def finish_pick_list(name: str, no_tracking: int = 0) -> dict:
	"""Finishes the open Pick List `name`. `no_tracking` says the packer chose "No tracking". Answers with the names of
	the Delivery Notes it made, and `hand_over`: those left unsubmitted for a Pickup point."""
	require_open_sheet(PICK_LIST, name)
	frappe.has_permission(PICK_LIST, "submit", doc=name, throw=True)

	pick_list = frappe.get_doc(PICK_LIST, name)
	tracking = pick_list.get(TRACKING_FIELDS[PICK_LIST])
	transporter = pick_list.get(TRANSPORTER_FIELDS[PICK_LIST])
	if not (tracking or cint(no_tracking)):
		frappe.throw(_("Scan the tracking number, or the No tracking code, first."))

	# ERPNext's own checks are the gate for each step, so a refusal says what ERPNext says.
	step(_("submit the Pick List"), pick_list.submit)

	notes = step(_("make the Delivery Note"), lambda: make_delivery_notes(name))
	hand_over = []
	for note_name in notes:
		note = frappe.get_doc(DELIVERY_NOTE, note_name)
		types = point_types(row.so_detail for row in note.items)
		if PICKUP in types:
			step(
				_("keep Delivery Note {0} for hand-over").format(note_name),
				lambda note=note, types=types: wait_for_hand_over(note, types),
			)
			hand_over.append(note_name)
			continue

		if tracking:
			note.set(TRACKING_FIELDS[DELIVERY_NOTE], tracking)

		if transporter:
			note.set(TRANSPORTER_FIELDS[DELIVERY_NOTE], transporter)

		step(_("submit Delivery Note {0}").format(note_name), note.submit)

	return {"pick_list": name, "delivery_notes": notes, "hand_over": hand_over}


def wait_for_hand_over(note, types: set[str]) -> None:
	"""Marks the draft note for hand-over, with every stock line scanned: the list's picks are its scans. A note with
	lines of a Pickup point and of another point is refused: its other lines would wait for the buyer too."""
	if types != {PICKUP}:
		raise frappe.ValidationError(
			_("it has lines of a Pickup point and of another point. Make one Pick List per point.")
		)

	note.set(HAND_OVER_FIELD, 1)
	note.set(SCAN_FLAG, 1)
	for row in note.items:
		if is_stock_item(row.item_code):
			setattr(row, SCANNED_FIELD, row.stock_qty)

	note.save()


def make_delivery_notes(name: str) -> list[str]:
	"""ERPNext's own `create_delivery` for the list. It answers the note only when it made one, so the notes are the
	new drafts that name the list on a line."""
	from erpnext.stock.doctype.pick_list.pick_list import create_delivery

	before = delivery_notes_of(name)
	create_delivery(name, target="Delivery Note")
	made = sorted(set(delivery_notes_of(name)) - set(before))
	if not made:
		raise frappe.ValidationError(_("ERPNext made no Delivery Note from this Pick List."))

	return made


def delivery_notes_of(pick_list: str) -> list[str]:
	"""The draft Delivery Notes that have a line from the Pick List."""
	return frappe.get_all(
		DELIVERY_NOTE_ITEM,
		filters={"against_pick_list": pick_list, "docstatus": 0, "parenttype": DELIVERY_NOTE},
		pluck="parent",
	)


def step(what: str, run):
	"""Runs one step. When ERPNext refuses it, the whole request is undone and the packer is told which step failed."""
	try:
		return run()
	except frappe.ValidationError as refusal:
		frappe.db.rollback()
		frappe.clear_messages()
		frappe.throw(
			_("Could not {0}: {1}<br>Nothing was submitted. Fix it and finish again.").format(what, refusal)
		)
