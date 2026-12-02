# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import apply as module
from hub_erp.purchasing import custom_fields, email_template, settings


@pytest.fixture
def site():
	"""A site with the ERP: its Custom Fields, Buying Settings values, records and site defaults, and every write."""
	state = SimpleNamespace(
		custom={},
		singles={},
		records={("Stock Entry Type", "Material Issue"), ("Role", "Purchase User")},
		defaults={},
		writes=[],
	)

	def create_custom_fields(fields_by_doctype):
		for doctype, fields in fields_by_doctype.items():
			for field in fields:
				if state.custom.get((doctype, field["fieldname"])) != field:
					state.custom[(doctype, field["fieldname"])] = field
					state.writes.append(f"{doctype}-{field['fieldname']}")

	def custom_of(doctype):
		return [fieldname for dt, fieldname in state.custom if dt == doctype]

	def set_single_value(doctype, field, value):
		state.singles[field] = value
		state.writes.append(field)

	def get_doc(values):
		def write():
			state.records.add((values["doctype"], values.get("name", values.get("parentfield"))))
			state.writes.append(values["doctype"])

		return mock.Mock(insert=write, db_insert=write)

	def exists(doctype, name):
		return (doctype, name["parentfield"] if isinstance(name, dict) else name) in state.records

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(custom_fields, "frappe", frappe),
		mock.patch.object(settings, "frappe", frappe),
		mock.patch.object(email_template, "frappe", frappe),
		mock.patch.object(custom_fields, "create_custom_fields", side_effect=create_custom_fields),
	):
		frappe.get_installed_apps.return_value = ["frappe", "erpnext"]
		frappe.get_all.side_effect = lambda doctype, filters, pluck: custom_of(filters["dt"])
		frappe.get_meta.side_effect = lambda doctype: SimpleNamespace(
			fields=[SimpleNamespace(fieldname=name) for name in ["last_native", *custom_of(doctype)]]
		)
		frappe.db.get_value.side_effect = lambda doctype, filters, field, order_by: (
			filters["field"] if filters["field"] in state.singles else None
		)
		frappe.db.get_single_value.side_effect = lambda doctype, field: state.singles.get(field)
		frappe.db.set_single_value.side_effect = set_single_value
		frappe.db.exists.side_effect = exists
		frappe.get_doc.side_effect = get_doc
		frappe.db.get_default.side_effect = state.defaults.get
		frappe.db.set_default.side_effect = state.defaults.__setitem__
		yield state


def test_a_second_apply_writes_nothing(site):
	assert module.apply_purchasing()
	assert site.writes
	site.writes.clear()
	assert module.apply_purchasing() == []
	assert site.writes == []
