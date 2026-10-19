# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.supplier_pi import check
from hub_erp.supplier_pi import quotation as module
from hub_erp.supplier_pi.rule import MISSING_ON_PI


class Row(dict):
	__getattr__ = dict.get


@pytest.fixture(autouse=True)
def frappe():
	def flt(value=0, *_):
		return float(value or 0)

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "fill_item_codes"),
		mock.patch.object(module, "flt", side_effect=flt),
		mock.patch.object(check, "flt", side_effect=flt),
	):
		frappe._.side_effect = lambda text: text
		frappe.bold.side_effect = lambda text: text
		frappe.throw.side_effect = RuntimeError
		yield frappe


def pi(*lines, allow_zero_qty=False):
	"""A quotation with a Missing on PI line and `lines` as (item, qty); the flag is as ERPNext's before_validate left it."""
	items = [Row(idx=1, item_code="MOTOR-1", qty=0, result=MISSING_ON_PI)]
	items += [
		Row(idx=i, item_code=item, qty=qty, result=None) for i, (item, qty) in enumerate(lines, start=2)
	]
	return SimpleNamespace(items=items, flags=SimpleNamespace(allow_zero_qty=allow_zero_qty))


def test_a_missing_on_pi_line_may_have_quantity_0():
	doc = pi(("MOTOR-2", 5))
	module.before_validate(doc)
	assert doc.flags.allow_zero_qty


def test_a_pi_line_with_quantity_0_is_refused():
	with pytest.raises(RuntimeError):
		module.before_validate(pi(("MOTOR-2", 0)))


def test_a_pi_line_with_quantity_0_passes_when_buying_settings_allows_it():
	doc = pi(("MOTOR-2", 0), allow_zero_qty=True)
	module.before_validate(doc)
	assert doc.flags.allow_zero_qty
