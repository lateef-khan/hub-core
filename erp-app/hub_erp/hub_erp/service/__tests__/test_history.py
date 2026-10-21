# License: MIT

from datetime import date, datetime
from unittest import mock

from hub_erp.service import history as module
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
