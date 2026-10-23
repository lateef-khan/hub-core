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


@pytest.fixture
def closed_site(site):
	"""A claim `WC-1` that its parts closed, for Issue `ISS-1`: its one Add part is no longer shipped, it has no visit
	and no invoice."""
	claim = Claim(
		status="Closed",
		issue="ISS-1",
		resolved_by="stock@example.com",
		resolution_date="2026-10-23 10:00:00",
		resolution_details="Every part went out; the last on Delivery Note DN-1.",
		parts=[Record(name="WCP-1", action="Add", item_code="BELT", delivery_name=None)],
		flags=SimpleNamespace(),
		save=mock.Mock(),
	)
	site.get_doc.return_value = claim
	site.db.exists.return_value = None
	site.get_all.side_effect = lambda doctype, **_k: ["BELT"] if doctype == "Item" else []
	with mock.patch.object(module.claims, "reopen_issue") as reopen_issue:
		yield SimpleNamespace(frappe=site, claim=claim, reopen_issue=reopen_issue)


def test_a_cancelled_delivery_note_opens_again_the_claim_its_parts_closed_and_its_issue(closed_site):
	module.reopen_when_parts_undone("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	claim = closed_site.claim
	assert (claim.status, claim.resolved_by, claim.resolution_date, claim.resolution_details) == (
		"Open",
		None,
		None,
		None,
	)
	assert claim.flags.ignore_permissions is True
	claim.save.assert_called_once_with()
	issue, note = closed_site.reopen_issue.call_args.args
	assert issue == "ISS-1"
	assert "DN-1" in note and "WC-1" in note


def test_a_claim_closed_by_a_fully_completed_visit_stays_closed(closed_site):
	closed_site.frappe.db.exists.return_value = "TASK-1"
	module.reopen_when_parts_undone("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	closed_site.claim.save.assert_not_called()
	closed_site.reopen_issue.assert_not_called()
	assert closed_site.frappe.db.exists.call_args.args == (
		"Task",
		{"warranty_claim": "WC-1", "status": "Completed", "completion_status": "Fully Completed"},
	)


def test_a_claim_whose_parts_are_still_all_shipped_stays_closed(closed_site):
	closed_site.claim.parts[0].delivery_name = "DN-2"
	module.reopen_when_parts_undone("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	closed_site.claim.save.assert_not_called()


@pytest.mark.parametrize("status", ["Open", "Work In Progress", "Cancelled"])
def test_a_claim_that_is_not_closed_is_left_alone(closed_site, status):
	closed_site.claim.status = status
	module.reopen_when_parts_undone("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	closed_site.claim.save.assert_not_called()


def test_a_claim_with_no_issue_opens_again_without_one(closed_site):
	closed_site.claim.issue = None
	module.reopen_when_parts_undone("WC-1", Record(doctype="Delivery Note", name="DN-1"))
	closed_site.claim.save.assert_called_once_with()
	closed_site.reopen_issue.assert_not_called()


def test_a_cancelled_shipment_asks_each_claim_of_its_parts_once_whether_to_open_again(site):
	site.db.get_value.side_effect = lambda doctype, name, field: (
		{"WCP-1": "WC-1", "WCP-2": "WC-1", "WCP-3": "WC-2"}[name] if field == "parent" else None
	)
	doc = shipment(parts=("WCP-1", "WCP-2", "WCP-3"))
	with mock.patch.object(module, "reopen_when_parts_undone") as reopen:
		module.on_shipment_gone(doc)
	assert [call.args for call in reopen.call_args_list] == [("WC-1", doc), ("WC-2", doc)]


def test_a_cancelled_invoice_that_moves_no_stock_asks_its_claim_whether_to_open_again_and_marks_nothing(site):
	site.db.get_value.side_effect = lambda doctype, name, field: "WC-1" if field == "parent" else None
	doc = shipment("Sales Invoice", update_stock=0)
	with mock.patch.object(module, "reopen_when_parts_undone") as reopen:
		module.on_shipment_gone(doc)
	assert [call.args for call in reopen.call_args_list] == [("WC-1", doc)]
	site.db.set_value.assert_not_called()


@pytest.mark.parametrize(
	"doc",
	[shipment(is_return=1), shipment("Sales Invoice", 1, 1)],
	ids=["return delivery note", "return invoice"],
)
def test_a_cancelled_return_opens_no_claim_again(site, doc):
	with mock.patch.object(module, "reopen_when_parts_undone") as reopen:
		module.on_shipment_gone(doc)
	reopen.assert_not_called()
	site.db.set_value.assert_not_called()


class Draft(Record):
	"""A new document as the button builds it: what was set, and the lines appended."""

	def update(self, values):
		self.__dict__.update(values)

	def append(self, table, line):
		self.__dict__.setdefault(table, []).append(line)


@pytest.fixture
def removed_site(site):
	"""A claim `WC-1` with a removed belt in stock (row `WCP-2`, no warehouse of its own) and an Add row; the Defective
	Parts Warehouse is `Defective - TC`."""
	claim = Claim(
		name="WC-1",
		status="Open",
		company="Test Company",
		parts=[
			Record(name="WCP-1", idx=1, action="Add", item_code="CONSOLE", qty=1, stock_entry=None,
				sent_out_doctype=None, sent_out_name=None),
			Record(name="WCP-2", idx=2, action="Remove", item_code="BELT", qty=2, serial_no=None,
				warehouse=None, stock_entry="MAT-STE-1", sent_out_doctype=None, sent_out_name=None),
		],
		add_comment=mock.Mock(),
		check_permission=mock.Mock(),
	)  # fmt: skip
	draft = Draft(name="NEW-1", insert=mock.Mock(), run_method=mock.Mock())
	site.get_doc.return_value = claim
	site.new_doc.side_effect = lambda doctype: draft.update({"doctype": doctype}) or draft
	site.db.get_value.side_effect = lambda doctype, name, field: (
		1 if field == "docstatus" else "Material Issue"
	)
	site.db.get_single_value.side_effect = lambda _doctype, field: (
		"Defective - TC" if field == "defective_parts_warehouse" else None
	)
	yield SimpleNamespace(frappe=site, claim=claim, draft=draft)


def test_scrapping_takes_the_removed_parts_out_of_the_defective_parts_warehouse(removed_site):
	made = module.scrap_removed_parts("WC-1")
	draft = removed_site.draft
	assert (draft.doctype, draft.stock_entry_type, draft.purpose) == (
		"Stock Entry",
		"Material Issue",
		"Material Issue",
	)
	assert [(line["item_code"], line["qty"], line["s_warehouse"]) for line in draft.items] == [
		("BELT", 2, "Defective - TC")
	]
	draft.insert.assert_called_once()
	removed_site.frappe.db.set_value.assert_any_call(
		"Warranty Claim Part", "WCP-2", {"sent_out_doctype": "Stock Entry", "sent_out_name": "NEW-1"}
	)
	assert made == [{"doctype": "Stock Entry", "name": "NEW-1"}]


def test_a_supplier_return_sends_the_removed_parts_back_at_zero_value(removed_site):
	module.return_removed_parts("WC-1", "Belt Co", "SUP-RMA-7")
	draft = removed_site.draft
	assert (draft.doctype, draft.is_return, draft.supplier, draft.supplier_rma_no) == (
		"Purchase Receipt",
		1,
		"Belt Co",
		"SUP-RMA-7",
	)
	assert not draft.get("return_against")
	[line] = draft.items
	assert (line["item_code"], line["qty"], line["warehouse"], line["rate"]) == (
		"BELT",
		-2.0,
		"Defective - TC",
		0,
	)
	removed_site.frappe.db.set_value.assert_any_call(
		"Warranty Claim Part", "WCP-2", {"sent_out_doctype": "Purchase Receipt", "sent_out_name": "NEW-1"}
	)


def test_a_removed_part_already_on_its_way_out_is_not_sent_out_twice(removed_site):
	removed_site.claim.parts[1].sent_out_doctype = "Stock Entry"
	removed_site.claim.parts[1].sent_out_name = "MAT-STE-2"
	removed_site.frappe.throw.side_effect = RuntimeError
	with mock.patch.object(module, "is_live", return_value=True), pytest.raises(RuntimeError):
		module.scrap_removed_parts("WC-1")
	removed_site.draft.insert.assert_not_called()


def test_a_removed_part_whose_receipt_is_still_a_draft_is_not_in_stock_to_send_out(removed_site):
	removed_site.frappe.db.get_value.side_effect = lambda doctype, name, field: 0
	removed_site.frappe.throw.side_effect = RuntimeError
	with pytest.raises(RuntimeError):
		module.return_removed_parts("WC-1", "Belt Co")


def test_cancelling_a_scrap_or_a_supplier_return_lets_the_part_be_sent_out_again(site):
	module.on_sent_out_gone(Record(doctype="Purchase Receipt", name="MAT-PR-RET-1"))
	site.db.set_value.assert_called_once_with(
		"Warranty Claim Part",
		{"sent_out_doctype": "Purchase Receipt", "sent_out_name": "MAT-PR-RET-1"},
		{"sent_out_doctype": None, "sent_out_name": None},
		update_modified=False,
	)
