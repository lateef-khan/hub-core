# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

from hub_erp.hub_core.report.installed_base import installed_base as module
from hub_erp.service.types.coverage_answer import CoverageAnswer


class Row(dict):
	__getattr__ = dict.get


def unit(name, **values):
	return SimpleNamespace(
		name=name,
		item_code="TREADMILL",
		item_name="Treadmill",
		installed_at=None,
		installation_date=None,
		maintenance_status=None,
		**values,
	)


def answer(parts=None, labor=None):
	return CoverageAnswer(
		parts_covered_until=parts,
		labor_covered_until=labor,
		parts_covered=False,
		labor_covered=False,
		coverages=(),
	)


def test_a_report_with_no_customer_lists_nothing_and_says_to_choose_one():
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "frappe") as frappe,
	):
		frappe._dict = Row
		_columns, rows, message = module.execute({})
		frappe.get_list.assert_not_called()
	assert rows == []
	assert message == "Choose a Customer to list their units."


def test_each_unit_of_the_customer_is_a_row_with_the_dates_its_coverage_gives():
	units = [
		unit(
			"SN-1",
		),
		unit("SN-2"),
	]
	units[0].installed_at = "Acme - Billing"
	units[0].installation_date = date(2026, 2, 3)
	units[0].maintenance_status = "Under Warranty"
	answers = {"SN-1": answer(date(2027, 2, 1), date(2026, 8, 1)), "SN-2": answer()}
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module.coverage, "resolve_many", return_value=answers) as resolve_many,
	):
		frappe._dict = Row
		frappe.get_list.return_value = units
		_columns, rows, _message = module.execute({"customer": "Acme", "item_code": "TREADMILL"})
	assert frappe.get_list.call_args.kwargs["filters"] == {"customer": "Acme", "item_code": "TREADMILL"}
	resolve_many.assert_called_once_with(["SN-1", "SN-2"])
	assert rows[0] == {
		"serial_no": "SN-1",
		"item_code": "TREADMILL",
		"item_name": "Treadmill",
		"installed_at": "Acme - Billing",
		"installation_date": date(2026, 2, 3),
		"maintenance_status": "Under Warranty",
		"parts_covered_until": date(2027, 2, 1),
		"labor_covered_until": date(2026, 8, 1),
	}
	assert rows[1]["parts_covered_until"] is None
