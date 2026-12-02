# License: MIT

import sys
import types
from unittest import mock

import pytest

from hub_erp.supplier_pi import no_price_insert as module


@pytest.fixture
def erpnext():
	"""The ERP's `get_item_details` module with an `insert_item_price` that keeps the contexts it is given."""
	inserted = []
	get_item_details = types.ModuleType("erpnext.stock.get_item_details")
	get_item_details.insert_item_price = inserted.append
	modules = {
		"erpnext": types.ModuleType("erpnext"),
		"erpnext.stock": types.ModuleType("erpnext.stock"),
		"erpnext.stock.get_item_details": get_item_details,
	}
	modules["erpnext.stock"].get_item_details = get_item_details
	with mock.patch.dict(sys.modules, modules), mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_value.return_value = None
		module.install()
		yield types.SimpleNamespace(call=get_item_details.insert_item_price, inserted=inserted, frappe=frappe)


def test_a_supplier_quotation_with_a_purchase_order_adds_no_item_price(erpnext):
	erpnext.call({"doctype": "Supplier Quotation", "purchase_order": "PUR-ORD-1", "item_code": "A"})
	assert erpnext.inserted == []


def test_a_form_asking_for_a_line_of_a_saved_pi_adds_no_item_price(erpnext):
	"""The form sends the quotation's name and not its fields; the saved quotation says it is a PI."""
	erpnext.frappe.db.get_value.return_value = "PUR-ORD-1"
	erpnext.call({"doctype": "Supplier Quotation", "name": "PUR-SQTN-1", "item_code": "A"})
	assert erpnext.inserted == []
	erpnext.frappe.db.get_value.assert_called_once_with("Supplier Quotation", "PUR-SQTN-1", "purchase_order")


@pytest.mark.parametrize(
	"ctx",
	[
		{"doctype": "Supplier Quotation", "purchase_order": None, "item_code": "A"},
		{"doctype": "Supplier Quotation", "name": "PUR-SQTN-2", "item_code": "A"},
		{"doctype": "Sales Order", "purchase_order": "PUR-ORD-1", "item_code": "A"},
		{"doctype": "Purchase Order", "item_code": "A"},
	],
)
def test_every_other_document_still_adds_its_item_price(erpnext, ctx):
	erpnext.call(ctx)
	assert erpnext.inserted == [ctx]


def test_installing_twice_wraps_the_step_once(erpnext):
	first = sys.modules["erpnext.stock.get_item_details"].insert_item_price
	module.install()
	assert sys.modules["erpnext.stock.get_item_details"].insert_item_price is first


def test_install_does_nothing_on_a_bench_without_erpnext():
	with mock.patch.dict(sys.modules, {"erpnext": None}):
		module.install()
