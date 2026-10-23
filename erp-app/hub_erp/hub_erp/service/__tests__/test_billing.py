# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service import billing as module


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "flt", side_effect=lambda value: float(value or 0)),
	):
		frappe.get_cached_value.return_value = "Warranty Expense - TC"
		yield frappe


class Record(SimpleNamespace):
	"""A document or a line as a hook sees it."""

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)


def row(**values):
	return Record(
		**{"given_under_warranty": 0, "rate": 0, "expense_account": "Cost of Goods Sold - TC", **values}
	)


def document(*rows):
	return Record(company="Test Company", items=list(rows))


def test_a_free_line_under_the_warranty_posts_its_cost_to_the_warranty_expense_account(site):
	free = row(given_under_warranty=1)
	paid = row(given_under_warranty=1, rate=60)
	plain = row()
	module.set_warranty_expense_account(document(free, paid, plain))
	assert free.expense_account == "Warranty Expense - TC"
	assert paid.expense_account == plain.expense_account == "Cost of Goods Sold - TC"


def test_without_a_warranty_expense_account_the_line_keeps_its_own_and_a_message_says_so(site):
	site.get_cached_value.return_value = None
	free = row(given_under_warranty=1)
	module.set_warranty_expense_account(document(free))
	assert free.expense_account == "Cost of Goods Sold - TC"
	site.msgprint.assert_called_once()


def test_a_document_with_no_free_line_is_left_alone(site):
	module.set_warranty_expense_account(document(row()))
	site.get_cached_value.assert_not_called()
	site.msgprint.assert_not_called()


def test_an_order_of_no_claim_tells_no_claim(site):
	module.on_order_update(Record())
	module.on_order_gone(Record())
	site.db.exists.assert_not_called()


def shipment(doctype="Delivery Note", is_return=0, update_stock=0, parts=("WCP-1",)):
	return Record(
		doctype=doctype,
		name="DN-1" if doctype == "Delivery Note" else "SI-1",
		is_return=is_return,
		update_stock=update_stock,
		items=[Record(warranty_claim_part=part) for part in parts] + [Record(warranty_claim_part=None)],
	)


def order_line(site, qty, delivered):
	"""Each part row is on the order line `SOI-1`, of `qty`, with `delivered` delivered."""
	site.db.get_value.side_effect = lambda doctype, name, field: (
		"SOI-1" if doctype == "Warranty Claim Part" else (qty, delivered)
	)


def test_a_delivery_note_that_ships_the_last_of_a_parts_line_is_written_on_the_part(site):
	order_line(site, 2, 2)
	module.on_shipment_submit(shipment())
	site.db.set_value.assert_called_once_with(
		"Warranty Claim Part",
		"WCP-1",
		{"delivery_doctype": "Delivery Note", "delivery_name": "DN-1"},
		update_modified=False,
	)


def test_a_part_that_is_only_partly_delivered_is_not_shipped_yet(site):
	order_line(site, 2, 1)
	module.on_shipment_submit(shipment())
	site.db.set_value.assert_not_called()


def test_a_sales_invoice_that_updates_stock_ships_the_part_too(site):
	order_line(site, 1, 1)
	module.on_shipment_submit(shipment("Sales Invoice", update_stock=1))
	assert site.db.set_value.call_args.args[2] == {
		"delivery_doctype": "Sales Invoice",
		"delivery_name": "SI-1",
	}


@pytest.mark.parametrize(
	"doc",
	[shipment(is_return=1), shipment("Sales Invoice", update_stock=0), shipment("Sales Invoice", 1, 1)],
	ids=["return delivery note", "invoice that moves no stock", "return invoice"],
)
def test_a_return_or_an_invoice_that_moves_no_stock_ships_nothing(site, doc):
	order_line(site, 1, 1)
	module.on_shipment_submit(doc)
	site.db.set_value.assert_not_called()


def test_cancelling_a_shipment_takes_the_shipped_mark_off_a_line_no_longer_all_delivered(site):
	order_line(site, 2, 1)
	module.on_shipment_gone(shipment())
	site.db.set_value.assert_called_once_with(
		"Warranty Claim Part",
		"WCP-1",
		{"delivery_doctype": None, "delivery_name": None},
		update_modified=False,
	)


def test_cancelling_one_shipment_of_a_line_still_all_delivered_keeps_the_mark(site):
	order_line(site, 2, 2)
	module.on_shipment_gone(shipment())
	site.db.set_value.assert_not_called()


class Claim(Record):
	def update(self, values):
		self.__dict__.update(values)


@pytest.fixture
def claim_site(site):
	"""A claim `WC-1` that is Open, with one Add part shipped on `DN-1`, no open visit and no invoice."""
	claim = Claim(
		status="Open",
		parts=[Record(name="WCP-1", action="Add", item_code="BELT", delivery_name="DN-1")],
		flags=SimpleNamespace(),
		save=mock.Mock(),
	)
	site.get_doc.return_value = claim
	site.db.exists.return_value = None
	site.get_all.side_effect = lambda doctype, **_k: ["BELT"] if doctype == "Item" else []
	site.session.user = "stock@example.com"
	with mock.patch.object(module, "now_datetime", return_value="2026-10-23 10:00:00"):
		yield SimpleNamespace(frappe=site, claim=claim)


def test_a_claim_whose_last_part_shipped_closes_as_a_person_would_close_it(claim_site):
	module.close_when_parts_done("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	claim = claim_site.claim
	assert (claim.status, claim.resolved_by, claim.resolution_date) == (
		"Closed",
		"stock@example.com",
		"2026-10-23 10:00:00",
	)
	assert "DN-1" in claim.resolution_details
	assert claim.flags.ignore_permissions is True
	claim.save.assert_called_once_with()


def test_a_claim_with_an_open_visit_waits_for_the_visit(claim_site):
	claim_site.frappe.db.exists.return_value = "TASK-1"
	module.close_when_parts_done("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	claim_site.claim.save.assert_not_called()
	assert claim_site.frappe.db.exists.call_args.args == (
		"Task",
		{"warranty_claim": "WC-1", "status": ("not in", ("Completed", "Cancelled"))},
	)


@pytest.mark.parametrize("status", ["Closed", "Cancelled"])
def test_a_claim_that_is_closed_or_cancelled_is_left_alone(claim_site, status):
	claim_site.claim.status = status
	module.close_when_parts_done("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	claim_site.claim.save.assert_not_called()


def test_a_claim_with_a_part_still_to_ship_stays_open(claim_site):
	claim_site.claim.parts.append(Record(name="WCP-2", action="Add", item_code="BELT", delivery_name=None))
	module.close_when_parts_done("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	claim_site.claim.save.assert_not_called()


def test_a_shipment_asks_each_claim_of_its_parts_once_whether_it_is_done(site):
	order_line(site, 1, 0)
	site.db.get_value.side_effect = lambda doctype, name, field: (
		{"WCP-1": "WC-1", "WCP-2": "WC-1", "WCP-3": "WC-2"}[name] if field == "parent" else None
	)
	doc = shipment(parts=("WCP-1", "WCP-2", "WCP-3"))
	with mock.patch.object(module, "close_when_parts_done") as close:
		module.on_shipment_submit(doc)
	assert [call.args for call in close.call_args_list] == [("WC-1", doc), ("WC-2", doc)]
