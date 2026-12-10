# License: MIT
"""Hub Core's runner of the agents of `hub_erp_agents` on Agno, by name (docs/agno/erp-jobs.md).

A company's background job calls `call_agent`; the schedule and Run Now queue `run_scheduled` (`ai_agents/schedule.py`).
Each run signs in with its own job note, scoped to the one agent or workflow, and its outcome goes on the agent's AI
Agent record.
"""

import json

import frappe
from frappe.utils import now_datetime
from pydantic import BaseModel, ValidationError

from hub_erp.ai_agents.agent_records import AI_AGENT
from hub_erp.ai_agents.run_checks import agno_url, runnable
from hub_erp.ai_agents.run_note import make_running_job_note
from hub_erp.ai_agents.types.agent_run_error import AgentRunError
from hub_erp.ai_agents.types.items_answer import ItemsAnswer
from hub_erp.external_api.agno.client import (
	AGENT_ANSWER_SECONDS,
	WORKFLOW_ANSWER_SECONDS,
	AgnoAgent,
	AgnoWorkflow,
)
from hub_erp.external_api.types.agent_reply import AgentReply
from hub_erp.external_api.types.external_api_error import ExternalApiError

NOTE_SPARE_SECONDS = 60
EMPTY_INPUT = "{}"
ITEMS_SUFFIX = "-items"
WORKFLOW = "Workflow"
COMPLETED = "Completed"
FAILED = "Failed"


def call_agent(agent: str, message: str | BaseModel) -> AgentReply:
	"""Run `agent` once on Agno for the background job that runs now, and keep the outcome on its record. A workflow
	takes `message` as its input, an agent as its question; a model goes as its JSON."""
	record = runnable(agent)
	text = message.model_dump_json() if isinstance(message, BaseModel) else message

	try:
		reply = _run(agent, agent, record.kind, text)
	except ExternalApiError as error:
		_keep_outcome(agent, FAILED, str(error))
		raise

	_keep_outcome(agent, COMPLETED, "", reply.run_id)
	return reply


def run_scheduled(agent: str) -> None:
	"""The run the schedule and Run Now queue. With items, the `<agent>-items` workflow lists the inputs and the agent
	runs once for each; without, once with `{}`. A failed run goes to the Error Log, and the next input still runs."""
	try:
		inputs = _inputs(agent)
	except (AgentRunError, ExternalApiError) as error:
		_keep_outcome(agent, FAILED, str(error))
		frappe.log_error(title=f"AI agent {agent}")
		return

	for message in inputs:
		try:
			call_agent(agent, message)
		except AgentRunError, ExternalApiError:
			frappe.log_error(title=f"AI agent {agent}")

		frappe.db.commit()


def _inputs(agent: str) -> list[str]:
	if not runnable(agent)["items"]:
		return [EMPTY_INPUT]

	reply = _run(agent, f"{agent}{ITEMS_SUFFIX}", WORKFLOW, EMPTY_INPUT)

	try:
		answer = ItemsAnswer.model_validate(reply.data)
	except ValidationError as error:
		raise AgentRunError(
			f'The {agent}{ITEMS_SUFFIX} workflow must answer {{"items": [...]}}: {error.errors()[0]["msg"]}'
		) from None

	return [item if isinstance(item, str) else json.dumps(item) for item in answer.items]


def _run(agent: str, agno_id: str, kind: str, text: str) -> AgentReply:
	"""One run of the agent or workflow `agno_id`, whose ERP calls use the rights of `agent`."""
	if kind == WORKFLOW:
		note = make_running_job_note(
			agent, AgnoWorkflow.scopes(agno_id), WORKFLOW_ANSWER_SECONDS + NOTE_SPARE_SECONDS
		)
		return AgnoWorkflow(agno_url(), note, agno_id).run(text)

	note = make_running_job_note(agent, AgnoAgent.scopes(agno_id), AGENT_ANSWER_SECONDS + NOTE_SPARE_SECONDS)
	return AgnoAgent(agno_url(), note, agno_id).ask(text)


def _keep_outcome(agent: str, outcome: str, error: str, run_id: str = "") -> None:
	"""Write the last run's fields alone: the record's save would also set the agent user's Enabled, and a run is not
	an edit of the record."""
	frappe.db.set_value(
		AI_AGENT,
		agent,
		{"last_run": now_datetime(), "last_outcome": outcome, "last_error": error, "last_run_id": run_id},
		update_modified=False,
	)
