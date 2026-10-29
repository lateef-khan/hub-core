# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import registration as module

# Frappe's own lists of the field types that hold no value.
LAYOUT = ("Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading")
TABLES = ("Table", "Table MultiSelect")


@pytest.fixture(autouse=True)
def frappe_types():
	with (
		mock.patch.object(module, "no_value_fields", LAYOUT),
		mock.patch.object(module, "table_fields", TABLES),
	):
		yield


def field(**values):
	return SimpleNamespace(
		**{
			"fieldname": "dealer",
			"fieldtype": "Data",
			"hidden": 0,
			"read_only": 0,
			"permlevel": 0,
			"reqd": 0,
			"allow_in_quick_entry": 0,
			**values,
		}
	)


def test_a_mandatory_field_a_company_added_is_in_the_dialog():
	assert module.is_extra_field(field(reqd=1))


def test_a_field_marked_allow_in_quick_entry_is_in_the_dialog():
	assert module.is_extra_field(field(allow_in_quick_entry=1))


def test_a_field_that_is_neither_is_not():
	assert not module.is_extra_field(field())


@pytest.mark.parametrize("fieldname", ["serial_no", "item_code", "customer", "company"])
def test_what_the_dialog_asks_for_itself_is_not_listed_again(fieldname):
	assert not module.is_extra_field(field(fieldname=fieldname, reqd=1))


@pytest.mark.parametrize(
	"changed",
	[
		{"hidden": 1},
		{"read_only": 1},
		{"permlevel": 1},
		{"fieldtype": "Section Break"},
		{"fieldtype": "Table"},
	],
)
def test_a_field_a_person_cannot_type_is_not_in_the_dialog(changed):
	assert not module.is_extra_field(field(reqd=1, **changed))


def test_a_serial_still_in_stock_is_not_taken_over():
	unit = mock.Mock(item_code="SR-TREADMILL", warehouse="Stores - SC", customer=None)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.return_value = unit
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._take_over("SR-STOCK-1", "Jane Alvarez", "SR-TREADMILL", {})
		frappe.throw.assert_called_once_with("SR-STOCK-1 is still in stock. Check the number.")
	unit.save.assert_not_called()


def test_a_proof_of_purchase_that_is_not_a_private_upload_is_refused():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.db.get_value.return_value = None
		frappe.session.user = "rep@example.com"
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._proof_file("/files/receipt.pdf")
		filters = frappe.db.get_value.call_args.args[1]
		assert filters["is_private"] == 1
		assert filters["file_url"] == "/files/receipt.pdf"
		assert filters["owner"] == "rep@example.com"


def test_no_proof_of_purchase_is_no_file():
	assert module._proof_file(None) is None
	assert module._proof_file("  ") is None


def test_the_proof_of_purchase_is_pointed_at_the_document_with_its_kind():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = True
		module._attach_proof("abc123", ("Warranty Coverage", "WC-0001"))
	frappe.db.set_value.assert_called_once_with(
		"File",
		"abc123",
		{
			"attached_to_doctype": "Warranty Coverage",
			"attached_to_name": "WC-0001",
			"document_type": "Proof of purchase",
		},
	)


def test_the_proof_of_purchase_is_still_attached_when_staff_removed_its_kind():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = None
		module._attach_proof("abc123", ("Serial No", "SR-1"))
	frappe.db.exists.assert_called_once_with("File Document Type", "Proof of purchase")
	frappe.db.set_value.assert_called_once_with(
		"File", "abc123", {"attached_to_doctype": "Serial No", "attached_to_name": "SR-1"}
	)


@pytest.mark.parametrize(
	"coverage_name, document",
	[("WC-0001", ("Warranty Coverage", "WC-0001")), (None, ("Serial No", "SR-1"))],
)
def test_the_proof_goes_on_the_coverage_or_else_on_the_serial(coverage_name, document):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "rule") as rule,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "claims"),
		mock.patch.object(module, "_make"),
		mock.patch.object(module, "_own_values", return_value={}),
		mock.patch.object(module, "_start_date"),
		mock.patch.object(module, "_proof_file", return_value="abc123"),
		mock.patch.object(module, "_attach_proof") as attach,
	):
		frappe.db.exists.side_effect = lambda doctype, name=None: doctype == "Customer"
		rule.periods_of.return_value.any = coverage_name is not None
		coverage.register.return_value = coverage_name
		module.register_serial("Jane", "SR-1", "T85", "2026-05-01", proof_of_purchase="/private/files/r.pdf")
	attach.assert_called_once_with("abc123", document)
