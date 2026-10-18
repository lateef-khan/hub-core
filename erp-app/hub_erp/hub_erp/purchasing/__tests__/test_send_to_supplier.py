# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import send_to_supplier as module


class Refused(Exception):
	pass


def _po(docstatus=0, supplier="Dyaco International"):
	rows = [
		SimpleNamespace(
			item_code="MOTOR-1",
			supplier_part_no="DY-4471",
			item_name="Motor 2.5HP",
			qty=20.0,
			uom="Nos",
			schedule_date="2026-11-30",
		),
		SimpleNamespace(
			item_code="BELT-9",
			supplier_part_no=None,
			item_name="Belt",
			qty=5.0,
			uom="Box",
			schedule_date=None,
		),
	]
	return SimpleNamespace(
		name="PUR-ORD-2026-00007",
		docstatus=docstatus,
		supplier=supplier,
		supplier_name=supplier,
		transaction_date="2026-10-18",
		schedule_date="2026-12-01",
		items=rows,
		check_permission=mock.MagicMock(),
		db_set=mock.MagicMock(),
	)


@pytest.fixture
def site():
	"""Frappe and everything it does for the send, with the supplier's recipients and Buying Settings set by the test."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make") as make,
		mock.patch.object(module, "save_file") as save_file,
		mock.patch.object(module, "build_po_excel", return_value=b"xlsx") as build,
		mock.patch.object(
			module, "split_emails", side_effect=lambda text: (text or "").split(",") if text else []
		),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
	):
		frappe._.side_effect = lambda message: message
		frappe.throw.side_effect = lambda message: (_ for _ in ()).throw(Refused(message))
		frappe.session.user = "buyer@example.com"
		frappe.get_meta.return_value.has_field.return_value = False
		frappe.db.get_single_value.return_value = None
		recipients = SimpleNamespace(
			po_email_to="a@dyaco.example,b@dyaco.example", po_email_cc="c@dyaco.example"
		)
		frappe.db.get_value.return_value = recipients
		save_file.return_value = SimpleNamespace(name="FILE-1")
		yield SimpleNamespace(
			frappe=frappe, make=make, save_file=save_file, build=build, recipients=recipients
		)


def _send(site, po):
	site.frappe.get_doc.return_value = po
	return module.send_to_supplier(po.name)


def test_a_supplier_with_no_to_address_is_refused_and_nothing_is_sent(site):
	site.recipients.po_email_to = ""
	po = _po()
	with pytest.raises(Refused, match="no email address"):
		_send(site, po)
	site.make.assert_not_called()
	po.db_set.assert_not_called()


def test_a_submitted_po_is_refused(site):
	po = _po(docstatus=1)
	with pytest.raises(Refused, match="Only a draft"):
		_send(site, po)
	site.make.assert_not_called()
	po.db_set.assert_not_called()


def test_a_user_who_cannot_write_the_po_is_stopped_before_anything_is_built(site):
	po = _po()
	po.check_permission.side_effect = Refused("no write")
	with pytest.raises(Refused):
		_send(site, po)
	po.check_permission.assert_called_once_with("write")
	site.build.assert_not_called()
	site.make.assert_not_called()


def test_the_excel_goes_to_the_to_list_with_the_cc_list_from_the_fixed_account(site):
	site.frappe.db.get_single_value.side_effect = lambda doctype, field: (
		"Purchasing Outgoing" if field == "fixed_email" else None
	)
	site.frappe.db.get_value.side_effect = lambda doctype, *args, **kwargs: (
		"purchasing@example.com" if doctype == "Email Account" else site.recipients
	)
	po = _po()
	_send(site, po)
	kwargs = site.make.call_args.kwargs
	assert kwargs["recipients"] == "a@dyaco.example,b@dyaco.example"
	assert kwargs["cc"] == "c@dyaco.example"
	assert kwargs["sender"] == "purchasing@example.com"
	assert kwargs["attachments"] == ["FILE-1"]
	assert kwargs["send_email"] is True
	site.save_file.assert_called_once_with(
		"PUR-ORD-2026-00007.xlsx", b"xlsx", "Purchase Order", "PUR-ORD-2026-00007", is_private=1
	)


def test_with_no_fixed_account_frappe_picks_the_sender(site):
	_send(site, _po())
	assert site.make.call_args.kwargs["sender"] is None


def test_a_sent_po_is_stamped_with_the_time_and_the_user_and_gets_a_new_modified_time(site):
	po = _po()
	stamp = _send(site, po)
	(sent,), options = po.db_set.call_args
	assert sent["sent_to_supplier_by"] == "buyer@example.com"
	assert sent["sent_to_supplier_on"] is module.now_datetime.return_value
	assert options.get("update_modified", True) is True
	assert set(stamp) == {"sent_to_supplier_on", "sent_to_supplier_by"}


def test_the_sheet_has_the_pos_lines_the_suppliers_part_names_and_the_header_date_when_a_line_has_none(site):
	sheet = module.build_sheet(_po(), {"MOTOR-1": "Drive motor 2.5HP"})
	assert [(line.item_code, line.supplier_part_name, line.required_by) for line in sheet.lines] == [
		("MOTOR-1", "Drive motor 2.5HP", date(2026, 11, 30)),
		("BELT-9", "", date(2026, 12, 1)),
	]
	assert sheet.lines[1].supplier_part_no == ""
