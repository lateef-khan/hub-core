# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.search.__tests__.fake_site import like
from hub_erp.service import installation as module


class Row(dict):
	__getattr__ = dict.get


def note(inst_date="2026-10-20", address="Acme - Billing", serials=("SN-1\nSN-2",), customer="Acme"):
	return SimpleNamespace(
		name="MAT-INS-1",
		customer=customer,
		customer_address=address,
		inst_date=inst_date,
		items=[SimpleNamespace(serial_no=serial) for serial in serials],
	)


@pytest.fixture
def site():
	site = mock.Mock(units={}, written={}, notes=[])
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))),
		mock.patch.object(
			module,
			"get_valid_serial_nos",
			side_effect=lambda text: [line.strip() for line in text.split("\n") if line.strip()],
		),
	):
		frappe.db.get_value.side_effect = lambda doctype, name, field, **_: (
			site.units.get(name, {}).get(field) if isinstance(field, str) else Row(site.units.get(name, {}))
		)

		def set_value(doctype, name, values):
			site.written.setdefault(name, {}).update(values)
			site.units.setdefault(name, {}).update(values)

		def get_all(doctype, filters, **_):
			if doctype == module.SERIAL_NO:
				return [
					n
					for n, u in site.units.items()
					if u.get("installation_note") == filters["installation_note"]
				]
			if doctype == "Installation Note Item":
				return [
					Row(parent=n["name"], serial_no=n["serials"])
					for n in site.notes
					if n["docstatus"] == 1 and n["name"] != filters["parent"][1]
				]
			return [
				Row(n)
				for n in site.notes
				if n["name"] in filters["name"][1] and n.get("customer") == filters["customer"]
			]

		frappe.db.set_value.side_effect = set_value
		frappe.get_all.side_effect = get_all
		site.frappe = frappe
		yield site


def test_an_installation_replaces_a_record_unless_the_record_is_later():
	with mock.patch.object(module, "getdate", side_effect=lambda value: date.fromisoformat(str(value))):
		assert module.replaces(None, "2026-10-20") is True
		assert module.replaces("2026-10-20", "2026-10-20") is True
		assert module.replaces("2026-10-20", "2026-11-01") is True
		assert module.replaces("2026-10-20", "2026-10-19") is False


def test_a_submitted_note_records_the_address_date_and_note_on_every_unit_in_it(site):
	module.on_installation_note_submit(note())
	record = {
		"installation_date": "2026-10-20",
		"installation_note": "MAT-INS-1",
		"installed_at": "Acme - Billing",
	}
	assert site.written == {"SN-1": record, "SN-2": record}


def test_a_note_with_no_address_leaves_the_address_as_it_is(site):
	module.on_installation_note_submit(note(address=None, serials=("SN-1",)))
	assert site.written == {"SN-1": {"installation_date": "2026-10-20", "installation_note": "MAT-INS-1"}}


def test_an_older_note_does_not_replace_a_later_installation(site):
	site.units = {"SN-1": {"installation_date": date(2026, 11, 5)}}
	module.on_installation_note_submit(note(serials=("SN-1\nSN-2",)))
	assert list(site.written) == ["SN-2"]


def test_cancelling_the_only_note_of_a_unit_clears_its_record(site):
	site.units = {"SN-1": {"installation_note": "MAT-INS-1"}, "SN-2": {"installation_note": "MAT-INS-1"}}
	site.notes = [{"name": "MAT-INS-1", "inst_date": "2026-10-20", "serials": "SN-1\nSN-2", "docstatus": 2}]
	module.on_installation_note_cancel(note())
	assert site.written == {"SN-1": module.EMPTY, "SN-2": module.EMPTY}


def test_cancelling_the_later_note_puts_back_the_earlier_one(site):
	site.notes = [
		{
			"name": "N1",
			"inst_date": "2026-10-01",
			"customer": "Acme",
			"customer_address": "Acme - Gym",
			"serials": "SN-1",
			"docstatus": 1,
		},
		{
			"name": "N0",
			"inst_date": "2026-09-01",
			"customer": "Acme",
			"customer_address": "Acme - Old",
			"serials": "SN-1",
			"docstatus": 1,
		},
		{"name": "SN-10-NOTE", "inst_date": "2026-10-03", "serials": "SN-10", "docstatus": 1},
		{
			"name": "N2",
			"inst_date": "2026-10-05",
			"customer_address": "Acme - Shop",
			"serials": "SN-1",
			"docstatus": 2,
		},
	]
	site.units = {
		"SN-1": {"customer": "Acme", "installation_note": "N2"},
		"N1": {"customer": "Acme"},
	}
	module.on_installation_note_cancel(SimpleNamespace(name="N2"))
	assert site.written == {
		"SN-1": {"installed_at": "Acme - Gym", "installation_date": "2026-10-01", "installation_note": "N1"}
	}


def test_cancelling_a_note_puts_back_only_a_note_of_the_unit_s_customer_and_keeps_the_address(site):
	site.notes = [
		{
			"name": "N1",
			"inst_date": "2026-10-07",
			"customer": "Acme",
			"customer_address": "Acme - Gym",
			"serials": "SN-1",
			"docstatus": 1,
		},
		{
			"name": "N2",
			"inst_date": "2026-10-05",
			"customer": "Beta",
			"customer_address": None,
			"serials": "SN-1",
			"docstatus": 1,
		},
		{
			"name": "N3",
			"inst_date": "2026-10-09",
			"customer": "Beta",
			"customer_address": "Beta - Shop",
			"serials": "SN-1",
			"docstatus": 2,
		},
	]
	site.units = {
		"SN-1": {"customer": "Beta", "installed_at": "Beta - Shop", "installation_note": "N3"},
		"N2": {"customer": "Beta"},
	}
	module.on_installation_note_cancel(SimpleNamespace(name="N3"))
	assert site.written == {"SN-1": {"installation_date": "2026-10-05", "installation_note": "N2"}}
	assert site.units["SN-1"]["installed_at"] == "Beta - Shop"


def test_an_earlier_note_for_a_customer_the_unit_left_is_not_put_back(site):
	site.notes = [
		{
			"name": "N1",
			"inst_date": "2026-10-01",
			"customer": "Acme",
			"customer_address": "Acme - Gym",
			"serials": "SN-1",
			"docstatus": 1,
		},
		{
			"name": "N2",
			"inst_date": "2026-10-05",
			"customer_address": "Beta - Gym",
			"serials": "SN-1",
			"docstatus": 2,
		},
	]
	site.units = {"SN-1": {"customer": "Beta", "installation_note": "N2"}, "N1": {"customer": "Acme"}}
	module.on_installation_note_cancel(SimpleNamespace(name="N2"))
	assert site.written == {"SN-1": module.EMPTY}


def test_a_unit_delivered_to_another_customer_loses_the_record(site):
	site.units = {
		"SN-1": {"customer": "Beta", "installation_note": "MAT-INS-1"},
		"MAT-INS-1": {"customer": "Acme"},
	}
	module.forget_if_moved("SN-1")
	assert site.written == {"SN-1": module.EMPTY}


def test_a_unit_still_with_its_customer_keeps_the_record(site):
	site.units = {
		"SN-1": {"customer": "Acme", "installation_note": "MAT-INS-1"},
		"MAT-INS-1": {"customer": "Acme"},
	}
	module.forget_if_moved("SN-1")
	assert site.written == {}


def test_a_record_typed_by_hand_is_never_cleared(site):
	site.units = {"SN-1": {"customer": None, "warehouse": None, "installation_note": None}}
	module.forget_if_moved("SN-1")
	assert site.written == {}


def test_the_note_lines_of_a_serial_with_an_underscore_are_read_by_the_serial_as_typed(site):
	module.latest_note("SN_1", "MAT-INS-0", "Acme")

	pattern = next(
		call.kwargs["filters"]["serial_no"][1]
		for call in site.frappe.get_all.call_args_list
		if call.args[0] == "Installation Note Item"
	)
	assert like("SN-2\nSN_1", pattern)
	assert not like("SNX1", pattern)
