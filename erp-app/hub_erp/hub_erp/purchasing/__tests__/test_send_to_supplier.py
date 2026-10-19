# License: MIT

import re
from datetime import date
from types import SimpleNamespace
from unittest import mock

import jinja2
import pytest

from hub_erp.purchasing import recipients as recipients_module
from hub_erp.purchasing import send_to_supplier as module


def frappe_split_emails(text):
	"""Frappe v16's `split_emails`: a tab or new line becomes a space, then it splits on commas outside quotes."""
	flat = re.sub(r"[\t\n\r]", " ", text or "")
	return [part.strip() for part in re.split(r'[,\n](?=(?:[^"]|"[^"]*")*$)', flat) if part.strip()]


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
	fields = {
		"name": "PUR-ORD-2026-00007",
		"supplier_name": supplier,
		"transaction_date": "2026-10-18",
		"schedule_date": "2026-12-01",
		"contact_email": "orders@dyaco.example",
	}
	return SimpleNamespace(
		docstatus=docstatus,
		supplier=supplier,
		items=rows,
		check_permission=mock.MagicMock(),
		db_set=mock.MagicMock(),
		as_dict=lambda: dict(fields),
		**fields,
	)


@pytest.fixture
def site():
	"""Frappe and everything it does for the send, with the supplier's recipients and Buying Settings set by the test."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "make") as make,
		mock.patch.object(module, "save_file") as save_file,
		mock.patch.object(module, "build_po_excel", return_value=b"xlsx") as build,
		mock.patch.object(recipients_module, "split_emails", side_effect=frappe_split_emails),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
		mock.patch.object(module, "get_email_template") as get_email_template,
	):
		frappe._.side_effect = lambda message: message
		frappe.throw.side_effect = lambda message: (_ for _ in ()).throw(Refused(message))
		frappe.session.user = "buyer@example.com"
		frappe.get_meta.return_value.has_field.return_value = False
		# Buying Settings, Purchase Order's Default Email Template, and the Email Templates a user can edit. Frappe renders a template against the PO;
		# here Jinja does, with the PO's fields as the context.
		settings = {"fixed_email": None}
		frappe.get_meta.return_value.default_email_template = "Purchase Order to Supplier"
		templates = {
			"Purchase Order to Supplier": ("Purchase Order {{ name }}", "<p>Dear {{ supplier_name }}</p>")
		}
		frappe.db.get_single_value.side_effect = lambda doctype, field: settings.get(field)

		def render(name, doc, sender=None):
			subject, response = templates[name]
			return {
				"subject": jinja2.Template(subject).render(doc),
				"message": jinja2.Template(response).render(doc),
				"use_html": 0,
			}

		get_email_template.side_effect = render
		recipients = SimpleNamespace(
			po_email_to="a@dyaco.example,b@dyaco.example", po_email_cc="c@dyaco.example"
		)
		frappe.db.get_value.return_value = recipients
		save_file.return_value = SimpleNamespace(name="FILE-1")
		yield SimpleNamespace(
			frappe=frappe,
			make=make,
			save_file=save_file,
			build=build,
			recipients=recipients,
			settings=settings,
			templates=templates,
		)


def _send(site, po):
	site.frappe.get_doc.return_value = po
	return module.send_to_supplier(po.name)


def test_a_supplier_with_no_to_address_is_refused_and_nothing_is_sent(site):
	site.recipients.po_email_to = ""
	po = _po()
	po.contact_email = ""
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
	site.settings["fixed_email"] = "Purchasing Outgoing"
	site.frappe.db.get_value.side_effect = lambda doctype, *args, **kwargs: (
		"purchasing@example.com" if doctype == "Email Account" else site.recipients
	)
	po = _po()
	_send(site, po)
	kwargs = site.make.call_args.kwargs
	assert kwargs["recipients"] == "a@dyaco.example, b@dyaco.example"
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


def test_the_subject_and_body_are_the_email_templates_rendered_against_the_po(site):
	_send(site, _po())
	kwargs = site.make.call_args.kwargs
	assert kwargs["subject"] == "Purchase Order PUR-ORD-2026-00007"
	assert kwargs["content"] == "<p>Dear Dyaco International</p>"
	assert kwargs["email_template"] == "Purchase Order to Supplier"
	assert kwargs["raw_html"] is False


def test_editing_the_template_changes_the_sent_text(site):
	site.templates["Purchase Order to Supplier"] = (
		"Order {{ name }} for {{ supplier_name }}",
		"Please ship by {{ schedule_date }}.",
	)
	_send(site, _po())
	kwargs = site.make.call_args.kwargs
	assert kwargs["subject"] == "Order PUR-ORD-2026-00007 for Dyaco International"
	assert kwargs["content"] == "Please ship by 2026-12-01."


def test_choosing_another_default_email_template_in_customize_form_sends_that_one(site):
	site.templates["Short order"] = ("PO {{ name }}", "See the Excel.")
	site.frappe.get_meta.return_value.default_email_template = "Short order"
	_send(site, _po())
	assert site.make.call_args.kwargs["subject"] == "PO PUR-ORD-2026-00007"


def test_with_no_default_email_template_the_send_is_refused_and_names_customize_form(site):
	site.frappe.get_meta.return_value.default_email_template = None
	po = _po()
	with pytest.raises(Refused, match="Customize Form > Purchase Order > Default Email Template"):
		_send(site, po)
	site.build.assert_not_called()
	site.make.assert_not_called()
	po.db_set.assert_not_called()


def test_addresses_on_separate_lines_each_get_the_email(site):
	site.recipients.po_email_to = "a@dyaco.example\r\nb@dyaco.example\n"
	site.recipients.po_email_cc = "c@dyaco.example\nd@dyaco.example"
	_send(site, _po())
	kwargs = site.make.call_args.kwargs
	assert kwargs["recipients"] == "a@dyaco.example, b@dyaco.example"
	assert kwargs["cc"] == "c@dyaco.example, d@dyaco.example"


def test_a_supplier_with_no_to_address_falls_back_to_the_pos_contact_email(site):
	site.recipients.po_email_to = ""
	_send(site, _po())
	assert site.make.call_args.kwargs["recipients"] == "orders@dyaco.example"
