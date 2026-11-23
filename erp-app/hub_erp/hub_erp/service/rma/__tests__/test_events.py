# License: MIT

from types import SimpleNamespace
from unittest import mock

from hub_erp.service.rma import events as module


def test_the_credit_note_erpnext_makes_from_a_return_delivery_note_takes_its_rma():
	note = SimpleNamespace(
		doctype="Delivery Note", name="DN-RET-1", is_return=1, issue_credit_note=1, rma="RMA-2026-00007"
	)
	note.get = lambda field, default=None: getattr(note, field, default)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "lines") as lines,
	):
		lines.lines_where.return_value = []
		frappe.get_all.return_value = ["SINV-RET-1"]
		module.on_delivery_note_submit(note)
	frappe.db.set_value.assert_called_once_with("Sales Invoice", "SINV-RET-1", "rma", "RMA-2026-00007")
