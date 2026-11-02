# License: MIT

from datetime import date
from types import SimpleNamespace
from unittest import mock

from hub_erp.hub_erp.report.installed_base import installed_base as module
from hub_erp.service.types.component_answer import ComponentAnswer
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


def part(component, until=None, covered=False, lifetime=False):
	return ComponentAnswer(component=component, covered_until=until, covered=covered, lifetime=lifetime)


def answer(*components):
	return CoverageAnswer(coverages=(), components=tuple(components))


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


def test_each_unit_of_the_customer_is_a_row_for_each_component_its_coverage_names():
	units = [unit("SN-1"), unit("SN-2")]
	units[0].installed_at = "Acme - Billing"
	units[0].installation_date = date(2026, 2, 3)
	units[0].maintenance_status = "Under Warranty"
	answers = {
		"SN-1": answer(
			part("Motor", date(2027, 2, 1), covered=True),
			part("Frame", covered=True, lifetime=True),
		),
		"SN-2": answer(),
	}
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
	unit_one = {
		"serial_no": "SN-1",
		"item_code": "TREADMILL",
		"item_name": "Treadmill",
		"installed_at": "Acme - Billing",
		"installation_date": date(2026, 2, 3),
		"maintenance_status": "Under Warranty",
	}
	assert rows[:2] == [
		{**unit_one, "component": "Motor", "covered_until": date(2027, 2, 1), "lifetime": 0},
		{**unit_one, "component": "Frame", "covered_until": None, "lifetime": 1},
	]


def test_a_unit_with_no_coverage_is_one_row_with_no_component():
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module.coverage, "resolve_many", return_value={"SN-2": answer()}),
	):
		frappe._dict = Row
		frappe.get_list.return_value = [unit("SN-2")]
		_columns, rows, _message = module.execute({"customer": "Acme"})
	assert [(row["serial_no"], row["component"], row["covered_until"], row["lifetime"]) for row in rows] == [
		("SN-2", None, None, 0)
	]


def test_a_coverage_with_no_component_is_the_row_of_the_whole_unit():
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.coverage, "_", side_effect=lambda text: text),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(
			module.coverage,
			"resolve_many",
			return_value={"SN-3": answer(part(None, date(2027, 2, 1), covered=True))},
		),
	):
		frappe._dict = Row
		frappe.get_list.return_value = [unit("SN-3")]
		_columns, rows, _message = module.execute({"customer": "Acme"})
	assert [(row["component"], row["covered_until"]) for row in rows] == [("Whole unit", date(2027, 2, 1))]
