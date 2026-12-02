# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.purchasing import pi_prices as module
from hub_erp.purchasing.types.pi_apply_error import PiApplyError
from hub_erp.purchasing.types.pi_line import PiLine, PriceRow


class Refused(Exception):
	pass


def price_on(rows, day):
	"""The price the ERP's lookup finds for the date: the newest row valid that day
	(`get_item_price`: valid_from <= day <= valid_upto, an empty date is open, newest valid_from first)."""
	valid = [row for row in rows if (row.valid_from or date.min) <= day <= (row.valid_upto or date.max)]
	return max(valid, key=lambda row: row.valid_from or date.min).rate if valid else None


def apply_change(rows, change):
	"""The rows after the change is written: the closed rows end the day before, then the new row."""
	closed = {name: last_day for name, last_day in change.close}
	return [
		PriceRow(row.name, row.rate, row.valid_from, closed.get(row.name, row.valid_upto)) for row in rows
	] + [PriceRow("new", change.rate, change.valid_from, change.valid_upto)]


OLD = PriceRow("IP-1", 10.0, date(2026, 1, 1), None)


def test_a_new_price_starts_on_the_pi_date_and_the_old_one_ends_the_day_before():
	change = module.plan_price_change([OLD], 11.0, date(2026, 11, 1))
	assert change.valid_from == date(2026, 11, 1)
	assert change.valid_upto is None
	assert change.close == (("IP-1", date(2026, 10, 31)),)


def test_a_lookup_before_the_pi_finds_the_old_price_and_from_the_pi_on_the_new_one():
	rows = apply_change([OLD], module.plan_price_change([OLD], 11.0, date(2026, 11, 1)))
	assert price_on(rows, date(2026, 10, 31)) == 10.0
	assert price_on(rows, date(2026, 11, 1)) == 11.0
	assert price_on(rows, date(2027, 3, 1)) == 11.0
	assert len(rows) == 2


def test_a_price_that_is_already_the_one_in_force_writes_nothing():
	assert module.plan_price_change([OLD], 10.0, date(2026, 11, 1)) is None


def test_a_price_that_only_an_older_open_row_has_is_written_over_the_newest_one():
	undated = PriceRow("IP-0", 9.0, None, None)
	change = module.plan_price_change([undated, OLD], 9.0, date(2026, 11, 1))
	rows = apply_change([undated, OLD], change)
	assert price_on(rows, date(2026, 10, 31)) == 10.0
	assert price_on(rows, date(2026, 11, 1)) == 9.0


def test_applying_the_same_pi_twice_writes_the_price_once():
	first = module.plan_price_change([OLD], 11.0, date(2026, 11, 1))
	rows = apply_change([OLD], first)
	assert module.plan_price_change(rows, 11.0, date(2026, 11, 1)) is None


def test_a_different_price_on_a_day_that_already_has_one_is_refused():
	rows = [OLD, PriceRow("IP-2", 11.0, date(2026, 11, 1), None)]
	with mock.patch.object(module, "frappe") as frappe:
		frappe._.side_effect = lambda message: message
		with pytest.raises(PiApplyError, match="starts on 2026-11-01 already"):
			module.plan_price_change(rows, 12.0, date(2026, 11, 1))


def test_a_pi_dated_before_a_later_price_ends_its_own_price_the_day_before_it():
	later = PriceRow("IP-2", 12.0, date(2026, 12, 1), None)
	change = module.plan_price_change([OLD, later], 11.0, date(2026, 11, 1))
	assert change.valid_upto == date(2026, 11, 30)
	rows = apply_change([OLD, later], change)
	assert [price_on(rows, d) for d in (date(2026, 10, 31), date(2026, 11, 15), date(2026, 12, 1))] == [
		10.0,
		11.0,
		12.0,
	]


def test_a_price_with_no_start_date_ends_the_day_before_the_pi():
	undated = PriceRow("IP-0", 9.0, None, None)
	change = module.plan_price_change([undated], 11.0, date(2026, 11, 1))
	assert change.close == (("IP-0", date(2026, 10, 31)),)


def test_a_row_that_ended_before_the_pi_is_left_alone():
	ended = PriceRow("IP-0", 9.0, date(2025, 1, 1), date(2025, 12, 31))
	assert module.plan_price_change([ended], 11.0, date(2026, 11, 1)).close == ()


LINE = PiLine(
	name="r1",
	item_code="MOTOR-1",
	uom="Nos",
	qty=10,
	rate=11.0,
	po_qty=10,
	list_rate=10.0,
	result="Price over tolerance",
	decision="Accept",
)


@pytest.fixture
def site():
	"""A site where Item Price has one row of the supplier for the item."""
	with mock.patch.object(module, "frappe") as frappe, mock.patch.object(module, "getdate") as getdate:
		getdate.side_effect = lambda value: value if isinstance(value, date) else date.fromisoformat(value)
		frappe.get_all.return_value = [
			SimpleNamespace(
				name="IP-1",
				price_list_rate=10.0,
				valid_from="2026-01-01",
				valid_upto=None,
				batch_no=None,
				packing_unit=0,
			),
			SimpleNamespace(
				name="IP-B",
				price_list_rate=7.0,
				valid_from="2026-01-01",
				valid_upto=None,
				batch_no="B1",
				packing_unit=0,
			),
		]
		frappe._.side_effect = lambda message: message
		yield frappe


def test_recording_a_price_ends_the_old_row_and_inserts_the_new_one(site):
	old = SimpleNamespace(valid_upto=None, save=mock.MagicMock())
	site.get_doc.side_effect = lambda *args: old if args == ("Item Price", "IP-1") else mock.MagicMock()
	assert module.record_price(LINE, "Dyaco", "Cost", date(2026, 11, 1), "PI 77 (SQ-1)") is True
	assert old.valid_upto == date(2026, 10, 31)
	old.save.assert_called_once()
	inserted = next(c.args[0] for c in site.get_doc.call_args_list if isinstance(c.args[0], dict))
	assert inserted == {
		"doctype": "Item Price",
		"price_list": "Cost",
		"item_code": "MOTOR-1",
		"uom": "Nos",
		"supplier": "Dyaco",
		"price_list_rate": 11.0,
		"valid_from": date(2026, 11, 1),
		"valid_upto": None,
		"note": "PI 77 (SQ-1)",
	}


def test_a_batch_price_is_not_the_price_in_force(site):
	site.get_doc.return_value = mock.MagicMock()
	assert module.record_price(LINE, "Dyaco", "Cost", date(2026, 11, 1), "PI") is True
	assert site.get_doc.call_args_list[0].args == ("Item Price", "IP-1")


def test_an_unchanged_price_writes_nothing(site):
	assert (
		module.record_price(
			PiLine("r1", "MOTOR-1", "Nos", 10, 10.0, 10, 10.0, "Match", ""),
			"Dyaco",
			"Cost",
			date(2026, 11, 1),
			"PI",
		)
		is False
	)
	site.get_doc.assert_not_called()


def test_a_price_list_in_another_currency_is_refused(site):
	site.db.get_value.return_value = SimpleNamespace(enabled=1, buying=1, currency="USD")
	with pytest.raises(PiApplyError, match="enabled buying list in EUR"):
		module.check_price_list("Cost", "EUR")
	module.check_price_list("Cost", "USD")


def test_the_suppliers_default_list_comes_before_the_buying_settings_list(site):
	site.db.get_value.return_value = "Dyaco Prices"
	site.db.get_single_value.return_value = "Cost"
	assert module.price_list_for("Dyaco") == "Dyaco Prices"
	site.db.get_value.return_value = None
	assert module.price_list_for("Dyaco") == "Cost"
	site.db.get_single_value.return_value = None
	with pytest.raises(PiApplyError, match="no price list for supplier Dyaco"):
		module.price_list_for("Dyaco")
