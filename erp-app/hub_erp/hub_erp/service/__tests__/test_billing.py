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
