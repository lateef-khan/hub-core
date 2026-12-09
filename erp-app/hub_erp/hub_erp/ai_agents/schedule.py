# License: MIT
"""The schedule of the agents of `hub_erp_agents`, and Run Now (docs/agno/erp-jobs.md).

Each minute, `enqueue_due` queues the run of each agent whose cron line is due, as the framework's Scheduled Job Type
decides it: the cron's next time after the last scheduled start has come. One job id per agent, so one run of an agent
at a time. The framework's Stopped box on this job's Scheduled Job Type stops every agent's schedule at once.
"""

from datetime import datetime

import frappe
from croniter import croniter
from frappe.utils import now_datetime

from hub_erp.ai_agents.agent_records import AGNO, AI_AGENT
from hub_erp.ai_agents.run_checks import agno_url, runnable
from hub_erp.ai_agents.types.agent_run_error import AgentRunError

RUN_SCHEDULED = "hub_erp.ai_agents.runs.run_scheduled"
JOB_PREFIX = "hub-ai-agent::"
JOB_SECONDS = 3600
SYSTEM_MANAGER = "System Manager"


def enqueue_due() -> None:
	"""`scheduler_events`, every minute."""
	now = now_datetime()
	records = frappe.get_all(
		AI_AGENT,
		filters={
			"service": AGNO,
			"runs_on": AGNO,
			"enabled": 1,
			"listed": 1,
			"paused": 0,
			"schedule": ["is", "set"],
		},
		fields=["name", "schedule", "last_scheduled", "creation"],
	)
	due = [
		record.name
		for record in records
		if is_due(record.schedule, record.last_scheduled or record.creation, now)
	]

	if not due:
		return

	connected = bool(agno_url())

	if not connected:
		frappe.logger("hub_erp").info(
			f"AI agents due, but the site is not connected to Agno: {', '.join(due)}"
		)

	for agent in due:
		frappe.db.set_value(AI_AGENT, agent, "last_scheduled", now, update_modified=False)

		if connected:
			queue_run(agent)


def is_due(schedule: str, since: datetime, now: datetime) -> bool:
	return croniter(schedule, since).get_next(datetime) <= now


@frappe.whitelist(methods=["POST"])
def run_now(agent: str) -> bool:
	"""The Run Now button of the AI Agent form: queue the agent's run as its schedule would. False when its run is
	already queued or running."""
	frappe.only_for(SYSTEM_MANAGER)

	try:
		runnable(agent)
	except AgentRunError as error:
		frappe.throw(str(error))

	return queue_run(agent)


def queue_run(agent: str) -> bool:
	"""Queue `run_scheduled` of `agent` on the long queue, unless its run is already queued or running."""
	job = frappe.enqueue(
		RUN_SCHEDULED,
		queue="long",
		timeout=JOB_SECONDS,
		job_id=f"{JOB_PREFIX}{agent}",
		deduplicate=True,
		agent=agent,
	)

	return job is not None
