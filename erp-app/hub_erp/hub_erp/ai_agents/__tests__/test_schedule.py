# License: MIT
"""The ERP's schedule of the agents of `hub_erp_agents`, and Run Now (docs/agno/erp-jobs.md). Due follows the
framework's Scheduled Job Type: the cron line's next time after the last scheduled start has come."""

from datetime import datetime
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.ai_agents import run_checks, schedule

NOW = datetime(2026, 12, 9, 10, 0)
RUNNABLE = {"service": "Agno", "kind": "Workflow", "listed": 1, "enabled": 1, "runs_on": "Agno", "items": 0}


class Site:
	"""The AI Agent records, the site config and the queue, in memory."""

	def __init__(self):
		self.records = {}
		self.queued = []
		self.held: set[str] = set()
		self.frappe = mock.MagicMock()
		self.frappe.conf = {"hub_agno_url": "http://agno:7777"}
		self.frappe.get_all.side_effect = self.get_all
		self.frappe.db.get_value.side_effect = self.get_value
		self.frappe.db.set_value.side_effect = lambda doctype, name, field, value, **_: self.records[
			name
		].update({field: value})
		self.frappe.enqueue.side_effect = self.enqueue
		self.frappe.throw.side_effect = lambda message: (_ for _ in ()).throw(ValueError(message))

	def add(self, agent: str, schedule: str = "", **fields) -> None:
		self.records[agent] = {
			**RUNNABLE,
			"schedule": schedule,
			"paused": 0,
			"last_scheduled": None,
			"creation": datetime(2026, 12, 1),
			**fields,
		}

	def get_all(self, doctype, filters, fields):
		def matches(record):
			return all(
				bool(record[field]) if value == ["is", "set"] else record[field] == value
				for field, value in filters.items()
			)

		return [
			SimpleNamespace(name=name, **{field: record[field] for field in fields if field != "name"})
			for name, record in self.records.items()
			if matches(record)
		]

	def get_value(self, doctype, name, fields, as_dict=False):
		record = self.records.get(name)
		return SimpleNamespace(**{field: record[field] for field in fields}) if record else None

	def enqueue(self, method, **kwargs):
		if kwargs["job_id"] in self.held:
			return None

		self.queued.append((method, kwargs))
		return SimpleNamespace(id=kwargs["job_id"])


@pytest.fixture
def site(monkeypatch):
	site = Site()

	for module in (schedule, run_checks):
		monkeypatch.setattr(module, "frappe", site.frappe)

	monkeypatch.setattr(run_checks, "_", lambda text: text)
	monkeypatch.setattr(schedule, "now_datetime", lambda: NOW)
	return site


@pytest.mark.parametrize(
	("cron", "since", "due"),
	[
		pytest.param("*/15 * * * *", datetime(2026, 12, 9, 9, 45), True, id="its next time is now"),
		pytest.param("*/15 * * * *", datetime(2026, 12, 9, 10, 0), False, id="its next time is 10:15"),
	],
)
def test_an_agent_is_due_when_its_crons_next_time_after_the_last_start_has_come(cron, since, due):
	assert schedule.is_due(cron, since, NOW) is due


def test_the_tick_queues_each_due_agent_once_on_the_long_queue_and_keeps_its_start(site):
	site.add("mail-drafter", "*/15 * * * *", last_scheduled=datetime(2026, 12, 9, 9, 45))
	site.add("later", "0 11 * * *", last_scheduled=datetime(2026, 12, 9, 9, 0))

	schedule.enqueue_due()

	assert site.queued == [
		(
			"hub_erp.ai_agents.runs.run_scheduled",
			{
				"queue": "long",
				"timeout": schedule.JOB_SECONDS,
				"job_id": "hub-ai-agent::mail-drafter",
				"deduplicate": True,
				"agent": "mail-drafter",
			},
		)
	]
	assert site.records["mail-drafter"]["last_scheduled"] == NOW
	assert site.records["later"]["last_scheduled"] == datetime(2026, 12, 9, 9, 0)


@pytest.mark.parametrize(
	"fields",
	[
		pytest.param({"paused": 1}, id="paused"),
		pytest.param({"enabled": 0}, id="turned off"),
		pytest.param({"runs_on": "Open WebUI"}, id="runs on open webui"),
		pytest.param({"listed": 0}, id="no app lists it"),
		pytest.param({"schedule": ""}, id="no schedule"),
	],
)
def test_the_tick_leaves_an_agent_alone_when_the_record_says_so(site, fields):
	site.add("mail-drafter", **{"schedule": "*/15 * * * *", **fields})

	schedule.enqueue_due()

	assert site.queued == []


def test_an_agent_never_started_is_due_from_its_records_creation(site):
	site.add("mail-drafter", "0 9 * * *", creation=datetime(2026, 12, 9, 8, 0))

	schedule.enqueue_due()

	assert [kwargs["agent"] for _, kwargs in site.queued] == ["mail-drafter"]


def test_a_site_not_connected_to_agno_queues_nothing_and_logs_once_per_due_time(site):
	site.frappe.conf["hub_agno_url"] = ""
	site.add("mail-drafter", "*/15 * * * *", last_scheduled=datetime(2026, 12, 9, 9, 45))

	schedule.enqueue_due()
	schedule.enqueue_due()

	assert site.queued == []
	site.frappe.logger.return_value.info.assert_called_once()


def test_run_now_queues_the_agents_run_as_its_schedule_would(site):
	site.add("helper")

	assert schedule.run_now("helper") is True

	assert [(method, kwargs["job_id"]) for method, kwargs in site.queued] == [
		("hub_erp.ai_agents.runs.run_scheduled", "hub-ai-agent::helper")
	]
	site.frappe.only_for.assert_called_once_with("System Manager")


def test_run_now_while_the_agents_run_is_queued_or_running_queues_nothing_more(site):
	site.add("helper")
	site.held.add("hub-ai-agent::helper")

	assert schedule.run_now("helper") is False


def test_run_now_refuses_an_agent_that_runs_on_open_webui_with_what_to_do(site):
	site.add("helper", runs_on="Open WebUI")

	with pytest.raises(ValueError, match="Set Runs On to Agno"):
		schedule.run_now("helper")

	assert site.queued == []
