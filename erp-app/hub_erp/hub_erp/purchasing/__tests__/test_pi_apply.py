# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import pi_apply as module


class Refused(Exception):
	pass


class Row(SimpleNamespace):
	def __init__(self, uom="Nos", **fields):
		super().__init__(uom=uom, **fields)

	def get(self, field, default=None):
		return getattr(self, field, default)


class Po:
	"""A draft Purchase Order with the three lines of the worked example."""

	def __init__(self, docstatus=0, supplier="Dyaco"):
		self.name = "PUR-ORD-1"
		self.docstatus = docstatus
		self.supplier = supplier
		self.schedule_date = "2026-12-01"
		self.items = [
			Row(item_code="MOTOR-1", qty=10, rate=10.0, price_list_rate=10.0),
			Row(item_code="BELT-9", qty=5, rate=4.0, price_list_rate=4.0),
			Row(item_code="DECK-3", qty=2, rate=50.0, price_list_rate=50.0),
		]
		self.check_permission = mock.MagicMock()
		self.save = mock.MagicMock(side_effect=self.validate)
		self.submit = mock.MagicMock(side_effect=self.validate)

	def validate(self):
		# As ERPNext does: two PO lines may not point to one PI line.
		links = [row.supplier_quotation_item for row in self.items if row.get("supplier_quotation_item")]
		if len(links) != len(set(links)):
			raise Refused("Duplicate row with same Supplier Quotation Item")

	def get(self, field):
		return self.items

	def remove(self, row):
		self.items.remove(row)

	def append(self, field, values):
		# As ERPNext does, a field not given is empty (None), not 0.
		row = Row(**{"qty": None, "rate": None, "price_list_rate": None, **values})
		self.items.append(row)
		return row


def pi_row(name, item, qty, rate, po_qty, list_rate, result, decision="", uom="Nos"):
	return SimpleNamespace(
		name=name,
		item_code=item,
		uom=uom,
		qty=qty,
		rate=rate,
		get=lambda field, default=None: {
			"po_qty": po_qty,
			"list_rate": list_rate,
			"result": result,
			"decision": decision,
		}.get(field, default),
	)


def pi(rows, **fields):
	values = {
		"name": "SQ-1",
		"docstatus": 0,
		"supplier": "Dyaco",
		"currency": "USD",
		"quotation_number": "PI-77",
		"transaction_date": "2026-11-01",
		"purchase_order": "PUR-ORD-1",
		"items": rows,
		**fields,
	}
	return SimpleNamespace(
		check_permission=mock.MagicMock(),
		get=lambda field, default=None: values.get(field, default),
		**values,
	)


def settled_pi():
	"""Motor: price up 10 to 11 over the tolerance and accepted. Belt: price matches. Deck: qty 2 to 3, accepted."""
	return pi(
		[
			pi_row("r1", "MOTOR-1", 10, 11.0, 10, 10.0, "Price over tolerance", "Accept"),
			pi_row("r2", "BELT-9", 5, 4.0, 5, 4.0, "Match"),
			pi_row("r3", "DECK-3", 3, 50.0, 2, 50.0, "Qty differs from the PO", "Accept"),
		]
	)


@pytest.fixture
def site():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "record_price") as record_price,
		mock.patch.object(module, "price_list_for", return_value="Cost"),
		mock.patch.object(module, "check_price_list") as check_price_list,
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
	):
		frappe._.side_effect = lambda message: message
		frappe.throw.side_effect = lambda message: (_ for _ in ()).throw(Refused(message))
		# Only Motor's price is new; the others are the price list's already.
		record_price.side_effect = lambda line, *args: line.item_code == "MOTOR-1"
		po = Po()
		frappe.get_doc.return_value = po
		yield SimpleNamespace(
			frappe=frappe, record_price=record_price, check_price_list=check_price_list, po=po
		)


def apply(sq):
	return module._apply(sq)


def test_a_line_that_says_ask_supplier_blocks_apply_and_nothing_is_written(site):
	sq = settled_pi()
	sq.items[1].get = lambda field, default=None: {"result": "Match", "decision": "Ask supplier"}.get(
		field, default
	)
	with pytest.raises(module.PiApplyError, match="These lines say Ask supplier: BELT-9"):
		apply(sq)
	site.record_price.assert_not_called()
	site.po.save.assert_not_called()
	site.po.submit.assert_not_called()


def test_a_settled_pi_changes_the_po_lines_and_confirms_the_po(site):
	result = apply(settled_pi())
	motor, belt, deck = site.po.items
	assert (motor.qty, motor.rate, motor.price_list_rate) == (10, 11.0, 11.0)
	assert (belt.qty, belt.rate) == (5, 4.0)
	assert (deck.qty, deck.rate) == (3, 50.0)
	assert result == {"prices": 1, "lines": 2, "open": [], "confirmed": True}
	site.po.submit.assert_called_once()
	site.po.save.assert_not_called()


def test_the_po_gets_the_pi_number_and_date_and_each_line_points_to_its_pi_line(site):
	apply(settled_pi())
	assert site.po.order_confirmation_no == "PI-77"
	assert site.po.order_confirmation_date == date(2026, 11, 1)
	assert [(row.supplier_quotation, row.supplier_quotation_item) for row in site.po.items] == [
		("SQ-1", "r1"),
		("SQ-1", "r2"),
		("SQ-1", "r3"),
	]


def test_prices_go_to_the_suppliers_price_list_dated_from_the_pi(site):
	apply(settled_pi())
	for call in site.record_price.call_args_list:
		assert call.args[1:] == ("Dyaco", "Cost", date(2026, 11, 1), "PI {} ({})".format("PI-77", "SQ-1"))
	site.check_price_list.assert_called_once_with("Cost", "USD")


def test_a_line_that_needs_a_decision_and_has_none_leaves_the_po_a_draft(site):
	sq = settled_pi()
	sq.items[0].get = lambda field, default=None: {"result": "Price over tolerance", "decision": ""}.get(
		field, default
	)
	result = apply(sq)
	motor = site.po.items[0]
	assert (motor.rate, motor.price_list_rate) == (10.0, 10.0)
	# Not linked: with Buying Settings' maintain_same_rate (on by default), ERPNext refuses to save a PO line
	# linked to a PI line of another rate.
	assert motor.get("supplier_quotation_item") is None
	assert result["open"] == ["MOTOR-1"]
	assert result["confirmed"] is False
	site.po.save.assert_called_once()
	site.po.submit.assert_not_called()


def test_a_price_within_the_tolerance_is_recorded_but_does_not_change_the_quantity(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 99, 10.4, 10, 10.0, "Price within tolerance"),
			pi_row("r2", "BELT-9", 5, 4.0, 5, 4.0, "Match"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
		]
	)
	apply(sq)
	assert (site.po.items[0].qty, site.po.items[0].rate) == (10, 10.4)


def test_a_po_line_with_no_pi_line_keeps_the_po_a_draft(site):
	sq = settled_pi()
	sq.items.pop()
	result = apply(sq)
	assert result["open"] == ["DECK-3"]
	site.po.submit.assert_not_called()


def test_not_on_po_with_add_to_po_adds_a_line_and_missing_on_pi_with_remove_from_po_removes_one(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 0, 0, 5, 4.0, "Missing on PI", "Remove from PO"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
			pi_row("r4", "FAN-2", 4, 8.0, 0, 0, "Not on PO", "Add to PO"),
		]
	)
	result = apply(sq)
	assert [(row.item_code, row.qty, row.rate) for row in site.po.items] == [
		("MOTOR-1", 10, 10.0),
		("DECK-3", 2, 50.0),
		("FAN-2", 4, 8.0),
	]
	assert site.po.items[2].schedule_date == "2026-12-01"
	assert result["confirmed"] is True


def decided(row, decision):
	result = row.get("result")
	row.get = lambda field, default=None: {"result": result, "decision": decision}.get(field, default)


def test_applying_again_after_a_decision_keeps_the_added_line_once_and_confirms_the_po(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 11.0, 10, 10.0, "Price over tolerance"),
			pi_row("r2", "BELT-9", 0, 0, 5, 4.0, "Missing on PI", "Remove from PO"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
			pi_row("r4", "FAN-2", 4, 8.0, 0, 0, "Not on PO", "Add to PO"),
		]
	)
	assert apply(sq)["confirmed"] is False
	decided(sq.items[0], "Accept")
	result = apply(sq)
	assert [(row.item_code, row.qty, row.rate, row.supplier_quotation_item) for row in site.po.items] == [
		("MOTOR-1", 10, 11.0, "r1"),
		("DECK-3", 2, 50.0, "r3"),
		("FAN-2", 4, 8.0, "r4"),
	]
	assert result == {"prices": 1, "lines": 1, "open": [], "confirmed": True}
	site.po.submit.assert_called_once()


def test_a_remove_line_added_to_the_pi_after_an_apply_removes_its_po_line_on_the_next_apply(site):
	sq = settled_pi()
	decided(sq.items[0], "")
	apply(sq)
	site.po.items.append(Row(item_code="FAN-2", qty=4, rate=8.0, price_list_rate=8.0))
	sq.items.append(pi_row("r5", "FAN-2", 0, 0, 4, 8.0, "Missing on PI", "Remove from PO"))
	decided(sq.items[0], "Accept")
	result = apply(sq)
	assert [row.item_code for row in site.po.items] == ["MOTOR-1", "BELT-9", "DECK-3"]
	assert result["confirmed"] is True


def belt_twice(site):
	"""The PO has BELT-9 on two lines: X of 5 and Y of 1, so 6 in all."""
	site.po.items.insert(2, Row(item_code="BELT-9", qty=1, rate=4.0, price_list_rate=4.0))


def test_remove_from_po_removes_every_po_line_of_the_item(site):
	belt_twice(site)
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
			pi_row("r2", "BELT-9", 0, 0, 6, 4.0, "Missing on PI", "Remove from PO"),
		]
	)
	result = apply(sq)
	assert [row.item_code for row in site.po.items] == ["MOTOR-1", "DECK-3"]
	assert result == {"prices": 1, "lines": 2, "open": [], "confirmed": True}


def test_a_matching_pi_line_puts_the_items_po_total_on_one_po_line(site):
	belt_twice(site)
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 6, 4.0, 6, 4.0, "Match"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
		]
	)
	result = apply(sq)
	assert [(row.item_code, row.qty, row.rate, row.supplier_quotation_item) for row in site.po.items] == [
		("MOTOR-1", 10, 10.0, "r1"),
		("BELT-9", 6, 4.0, "r2"),
		("DECK-3", 2, 50.0, "r3"),
	]
	assert result == {"prices": 1, "lines": 2, "open": [], "confirmed": True}
	site.po.submit.assert_called_once()


def test_an_accepted_quantity_is_the_items_total_on_one_po_line(site):
	belt_twice(site)
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 7, 4.0, 6, 4.0, "Qty differs from the PO", "Accept"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
		]
	)
	result = apply(sq)
	assert [(row.item_code, row.qty) for row in site.po.items] == [
		("MOTOR-1", 10),
		("BELT-9", 7),
		("DECK-3", 2),
	]
	assert site.po.items[1].supplier_quotation_item == "r2"
	assert result == {"prices": 1, "lines": 2, "open": [], "confirmed": True}
	assert apply(sq)["lines"] == 0


def test_two_pi_lines_of_an_item_on_one_po_line_settle_it(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 4, 4.0, 5, 4.0, "Match"),
			pi_row("r3", "BELT-9", 1, 4.0, 5, 4.0, "Match"),
			pi_row("r4", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
		]
	)
	result = apply(sq)
	assert [(row.item_code, row.qty, row.rate) for row in site.po.items] == [
		("MOTOR-1", 10, 10.0),
		("BELT-9", 5, 4.0),
		("DECK-3", 2, 50.0),
	]
	assert result["confirmed"] is True


@pytest.mark.parametrize(
	("first", "second", "rates"),
	[
		(
			("r2", "BELT-9", 5, 10.0, 6, 10.0, "Match"),
			("r3", "BELT-9", 1, 10.2, 6, 10.0, "Price within tolerance"),
			"10.0, 10.2",
		),
		(
			("r2", "BELT-9", 5, 10.0, 6, 10.0, "Qty differs from the PO", "Accept"),
			("r3", "BELT-9", 2, 11.0, 6, 10.0, "Qty differs from the PO", "Accept"),
			"10.0, 11.0",
		),
	],
)
def test_pi_lines_of_one_item_at_different_prices_are_refused_before_any_price_is_written(
	site, first, second, rates
):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 11.0, 10, 10.0, "Price over tolerance", "Accept"),
			pi_row(*first),
			pi_row(*second),
		]
	)
	with pytest.raises(module.PiApplyError, match=f"The PI lines of BELT-9 have different prices: {rates}"):
		apply(sq)
	site.record_price.assert_not_called()
	site.po.save.assert_not_called()
	site.po.submit.assert_not_called()


def test_an_undecided_line_holds_every_po_line_of_its_item_unlinked(site):
	belt_twice(site)
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 6, 5.0, 6, 4.0, "Price over tolerance"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
		]
	)
	result = apply(sq)
	belts = [row for row in site.po.items if row.item_code == "BELT-9"]
	assert [(row.qty, row.rate, row.get("supplier_quotation_item")) for row in belts] == [
		(5, 4.0, None),
		(1, 4.0, None),
	]
	assert result["open"] == ["BELT-9"]
	decided(sq.items[1], "Accept")
	assert apply(sq)["confirmed"] is True
	belts = [row for row in site.po.items if row.item_code == "BELT-9"]
	assert [(row.qty, row.rate, row.supplier_quotation_item) for row in belts] == [(6, 5.0, "r2")]


def test_a_pi_line_in_another_unit_than_its_po_line_is_refused(site):
	sq = settled_pi()
	sq.items[1] = pi_row("r2", "BELT-9", 5, 4.0, 5, 4.0, "Match", uom="Box")
	with pytest.raises(
		module.PiApplyError, match="BELT-9 is in Box on the PI and in Nos on the Purchase Order"
	):
		apply(sq)
	site.po.submit.assert_not_called()
	site.po.save.assert_not_called()


def test_an_added_line_whose_pi_unit_changed_is_refused_on_the_next_apply(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 10, 10.0, 10, 10.0, "Match"),
			pi_row("r2", "BELT-9", 5, 4.0, 5, 4.0, "Match"),
			pi_row("r3", "DECK-3", 2, 50.0, 2, 50.0, "Match"),
			pi_row("r4", "FAN-2", 4, 8.0, 0, 0, "Not on PO", "Add to PO"),
		]
	)
	apply(sq)
	sq.items[3] = pi_row("r4", "FAN-2", 4, 8.0, 0, 0, "Not on PO", "Add to PO", uom="Box")
	with pytest.raises(
		module.PiApplyError, match="FAN-2 is in Box on the PI and in Nos on the Purchase Order"
	):
		apply(sq)


def test_a_line_added_to_the_po_and_the_pi_after_an_apply_is_taken_on_the_next_apply(site):
	sq = settled_pi()
	decided(sq.items[0], "")
	apply(sq)
	site.po.items.append(Row(item_code="FAN-2", qty=4, rate=8.0, price_list_rate=8.0))
	sq.items.append(pi_row("r5", "FAN-2", 4, 8.0, 4, 8.0, "Match"))
	decided(sq.items[0], "Accept")
	result = apply(sq)
	assert site.po.items[3].supplier_quotation_item == "r5"
	assert result["confirmed"] is True


def test_a_po_that_would_be_left_with_no_lines_is_refused(site):
	sq = pi(
		[
			pi_row("r1", "MOTOR-1", 0, 0, 10, 10.0, "Missing on PI", "Remove from PO"),
			pi_row("r2", "BELT-9", 0, 0, 5, 4.0, "Missing on PI", "Remove from PO"),
			pi_row("r3", "DECK-3", 0, 0, 2, 50.0, "Missing on PI", "Remove from PO"),
		]
	)
	with pytest.raises(module.PiApplyError, match="Every line of Purchase Order PUR-ORD-1 is removed"):
		apply(sq)
	site.po.submit.assert_not_called()


def test_a_pi_for_a_po_that_is_not_a_draft_is_refused(site):
	site.frappe.get_doc.return_value = Po(docstatus=1)
	with pytest.raises(module.PiApplyError, match="is not a draft any more"):
		apply(settled_pi())


def test_a_pi_for_another_suppliers_po_is_refused(site):
	site.frappe.get_doc.return_value = Po(supplier="Acme")
	with pytest.raises(module.PiApplyError, match="is for supplier Acme, not Dyaco"):
		apply(settled_pi())


def test_a_pi_with_no_po_or_no_number_is_refused(site):
	with pytest.raises(module.PiApplyError, match="Choose the Purchase Order"):
		apply(pi(settled_pi().items, purchase_order=None))
	with pytest.raises(module.PiApplyError, match="Enter the PI number"):
		apply(pi(settled_pi().items, quotation_number=None))


def test_a_pi_line_whose_item_left_the_po_asks_for_a_new_check(site):
	site.po.items.pop(0)
	with pytest.raises(module.PiApplyError, match="MOTOR-1 is not on Purchase Order PUR-ORD-1 any more"):
		apply(settled_pi())


def test_apply_shows_the_refusal_to_the_user(site):
	site.frappe.get_doc.side_effect = lambda doctype, name: (
		settled_pi() if doctype == "Supplier Quotation" else Po(docstatus=1)
	)
	with pytest.raises(Refused, match="is not a draft any more"):
		module.apply_pi("SQ-1")
