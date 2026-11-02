# License: MIT

from datetime import date, datetime
from types import SimpleNamespace
from unittest import mock

from hub_erp.hub_erp.report.service_history import service_history
from hub_erp.service import history as module
from hub_erp.service.types.component_answer import ComponentAnswer
from hub_erp.service.types.coverage_answer import CoverageAnswer
from hub_erp.service.types.history_event import HistoryEvent


def as_day(value):
	return value.date() if isinstance(value, datetime) else value


def test_events_are_listed_newest_day_first_whether_a_source_gives_a_time_or_only_a_day():
	delivered = HistoryEvent(when=datetime(2026, 3, 1, 9, 30), kind="Stock Out")
	installed = HistoryEvent(when=date(2026, 3, 2), kind="Installed")
	claim = HistoryEvent(when=date(2027, 1, 15), kind="Warranty Claim")
	with (
		mock.patch.object(
			module, "hook_functions", return_value=[lambda sn: [delivered], lambda sn: [installed, claim]]
		),
		mock.patch.object(module, "getdate", side_effect=as_day),
	):
		assert module.events_for("SN-1") == [claim, installed, delivered]


def test_on_one_day_the_later_source_comes_first_and_a_source_keeps_its_own_order_reversed():
	first_stock = HistoryEvent(when=datetime(2026, 3, 1, 8, 0), kind="Stock In")
	second_stock = HistoryEvent(when=datetime(2026, 3, 1, 9, 0), kind="Stock Out")
	installed = HistoryEvent(when=date(2026, 3, 1), kind="Installed")
	with (
		mock.patch.object(
			module,
			"hook_functions",
			return_value=[lambda sn: [first_stock, second_stock], lambda sn: [installed]],
		),
		mock.patch.object(module, "getdate", side_effect=as_day),
	):
		assert module.events_for("SN-1") == [installed, second_stock, first_stock]


def test_every_source_is_asked_for_the_unit():
	asked = []
	with mock.patch.object(
		module, "hook_functions", return_value=[lambda sn: asked.append(sn) or [], lambda sn: []]
	):
		assert module.events_for("SN-9") == []
	assert asked == ["SN-9"]


def test_the_service_history_summary_has_one_segment_for_each_component_in_the_order_listed():
	unit = SimpleNamespace(item_code="F85", item_name="Treadmill", customer="Acme", installed_at=None)
	answer = CoverageAnswer(
		coverages=("WC-1",),
		components=(
			ComponentAnswer(component="Frame", covered_until=None, covered=True, lifetime=True),
			ComponentAnswer(component="Motor", covered_until=date(2027, 1, 1), covered=True, lifetime=False),
			ComponentAnswer(component="Deck", covered_until=None, covered=False, lifetime=False),
		),
	)
	with (
		mock.patch.object(service_history, "_", side_effect=lambda text: text),
		mock.patch.object(service_history, "escape_html", side_effect=lambda text: text),
		mock.patch.object(service_history, "frappe") as frappe,
		mock.patch.object(service_history.coverage, "resolve", return_value=answer),
	):
		frappe.db.get_value.return_value = unit
		frappe.format.side_effect = lambda value, _type: value.isoformat()
		line = service_history.summary("SN-1")
	assert line == (
		"F85 Treadmill · Customer: Acme · Installed at: none · Frame: lifetime · "
		"Motor covered until: 2027-01-01 · Deck covered until: none"
	)
