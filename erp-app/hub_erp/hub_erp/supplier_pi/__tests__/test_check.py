# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.supplier_pi import check as module
from hub_erp.supplier_pi import rule


class Row(dict):
	__getattr__ = dict.get

	def __setattr__(self, name, value):
		self[name] = value

	def set(self, name, value):
		self[name] = value


class Doc:
	"""A Supplier Quotation: its lines are rows that read and write as attributes."""

	def __init__(self, lines, purchase_order="PO-1", supplier="Dyaco"):
		self.items = [Row(line) for line in lines]
		self.purchase_order = purchase_order
		self.supplier = supplier

	def append(self, _table, values):
		self.items.append(Row(values))

	def remove(self, row):
		self.items.remove(row)


def line(item_code, qty, rate, conversion_factor=1, **more):
	return {"item_code": item_code, "qty": qty, "rate": rate, "conversion_factor": conversion_factor, **more}


def po_line(item_code, qty, conversion_factor=1, uom="Nos"):
	return Row(
		item_code=item_code,
		qty=qty,
		conversion_factor=conversion_factor,
		uom=uom,
		stock_uom="Nos",
		item_name=item_code,
		description=item_code,
	)


@pytest.fixture
def site():
	"""A PO, the price list's rates by item, and Buying Settings' tolerance."""
	state = SimpleNamespace(po_items=[], list_rates={}, tolerance=5.0)

	def get_doc(doctype, name):
		assert (doctype, name) == ("Purchase Order", "PO-1")
		return SimpleNamespace(name="PO-1", supplier="Dyaco", items=state.po_items)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "flt", side_effect=lambda value=0, *_: float(value or 0)),
		mock.patch.object(
			module,
			"list_rates",
			side_effect=lambda doc, rows: [state.list_rates.get(r.item_code) for r in rows],
		),
	):
		frappe.get_doc.side_effect = get_doc
		frappe.db.get_single_value.side_effect = lambda *_: state.tolerance
		frappe._.side_effect = lambda text: text
		frappe.throw.side_effect = RuntimeError
		yield state


def results(doc):
	return {row.item_code: (row.result, row.po_qty, row.list_rate, row.change_pct) for row in doc.items}


def test_each_line_is_checked_against_the_price_list_and_the_po(site):
	"""PO: A 10, B 5. PI: A 12 at 105, C 3 at 8. List rates: A 100, C none.
	A: 12 against 10 is a different quantity, and 105 against 100 is +5%. C is not on the PO and has no list rate.
	B is on the PO and not on the PI, so it gets a line of its own with quantity 0."""
	site.po_items = [po_line("A", 10), po_line("B", 5)]
	site.list_rates = {"A": 100.0}
	doc = Doc([line("A", 12, 105.0), line("C", 3, 8.0)])
	module.check_against_po(doc)
	assert results(doc) == {
		"A": (rule.QTY_DIFFERS, 10, 100, 5),
		"C": (rule.NOT_ON_PO, 0, 0, 0),
		"B": (rule.MISSING_ON_PI, 5, 0, 0),
	}
	missing = doc.items[-1]
	assert (missing.qty, missing.rate, missing.uom, missing.stock_uom) == (0, 0, "Nos", "Nos")


def test_a_line_that_matches_the_po_and_the_price_is_a_match(site):
	site.po_items = [po_line("A", 10)]
	site.list_rates = {"A": 100.0}
	doc = Doc([line("A", 10, 100.0)])
	module.check_against_po(doc)
	assert results(doc) == {"A": (rule.MATCH, 10, 100, 0)}


def test_quantities_are_compared_in_stock_units_and_shown_in_the_lines_unit(site):
	"""The PI says 2 boxes of 6; the PO says 12 pieces. That is the same quantity, and the PO's is 2 boxes."""
	site.po_items = [po_line("A", 12)]
	site.list_rates = {"A": 60.0}
	doc = Doc([line("A", 2, 60.0, conversion_factor=6, uom="Box")])
	module.check_against_po(doc)
	assert results(doc) == {"A": (rule.MATCH, 2, 60, 0)}


def test_lines_of_one_item_count_together(site):
	"""6 + 4 on the PI is the 10 on the PO. Two PO lines of one item are one quantity too."""
	site.po_items = [po_line("A", 7), po_line("A", 3)]
	site.list_rates = {"A": 10.0}
	doc = Doc([line("A", 6, 10.0), line("A", 4, 10.0)])
	module.check_against_po(doc)
	assert [row.result for row in doc.items] == [rule.MATCH, rule.MATCH]


def test_the_tolerance_is_buying_settings(site):
	site.po_items = [po_line("A", 10)]
	site.list_rates = {"A": 100.0}
	site.tolerance = 10.0
	doc = Doc([line("A", 10, 108.0)])
	module.check_against_po(doc)
	assert doc.items[0].result == rule.PRICE_WITHIN_TOLERANCE
	site.tolerance = 7.0
	module.check_against_po(doc)
	assert doc.items[0].result == rule.PRICE_OVER_TOLERANCE


def test_a_missing_line_goes_away_when_the_pi_gets_the_item_and_stays_with_its_decision_while_it_lacks_it(
	site,
):
	site.po_items = [po_line("A", 10), po_line("B", 5)]
	site.list_rates = {"A": 100.0, "B": 20.0}
	doc = Doc([line("A", 10, 100.0)])
	module.check_against_po(doc)
	(missing,) = [row for row in doc.items if row.item_code == "B"]
	missing.decision = rule.ASK_SUPPLIER
	missing.note = "asked on Monday"
	module.check_against_po(doc)
	(still,) = [row for row in doc.items if row.item_code == "B"]
	assert (still.decision, still.note, len(doc.items)) == (rule.ASK_SUPPLIER, "asked on Monday", 2)
	doc.items[-1].qty = 5
	doc.items[-1].rate = 20.0
	module.check_against_po(doc)
	assert [row.item_code for row in doc.items] == ["A", "B"]
	assert doc.items[-1].result == rule.MATCH
	assert doc.items[-1].decision == ""


def test_a_missing_line_for_an_item_that_left_the_po_goes_away(site):
	site.po_items = [po_line("A", 10), po_line("B", 5)]
	site.list_rates = {"A": 100.0}
	doc = Doc([line("A", 10, 100.0)])
	module.check_against_po(doc)
	site.po_items = [po_line("A", 10)]
	module.check_against_po(doc)
	assert [row.item_code for row in doc.items] == ["A"]


def test_a_decision_is_cleared_when_it_no_longer_fits_the_result(site):
	site.po_items = [po_line("A", 10)]
	site.list_rates = {"A": 100.0}
	doc = Doc([line("A", 10, 120.0)])
	module.check_against_po(doc)
	doc.items[0].decision = rule.ACCEPT
	module.check_against_po(doc)
	assert doc.items[0].decision == rule.ACCEPT
	doc.items[0].rate = 100.0
	module.check_against_po(doc)
	assert (doc.items[0].result, doc.items[0].decision) == (rule.MATCH, "")


def test_a_po_of_another_supplier_is_refused(site):
	site.po_items = [po_line("A", 10)]
	doc = Doc([line("A", 10, 100.0)], supplier="Other Co")
	with pytest.raises(RuntimeError):
		module.check_against_po(doc)


def test_taking_the_po_off_removes_the_missing_lines_and_the_check_columns(site):
	site.po_items = [po_line("A", 10), po_line("B", 5)]
	site.list_rates = {"A": 100.0}
	doc = Doc([line("A", 12, 105.0)])
	module.check_against_po(doc)
	module.clear_check(doc)
	assert [row.item_code for row in doc.items] == ["A"]
	assert (doc.items[0].result, doc.items[0].po_qty, doc.items[0].change_pct, doc.items[0].decision) == (
		"",
		0,
		0,
		"",
	)
