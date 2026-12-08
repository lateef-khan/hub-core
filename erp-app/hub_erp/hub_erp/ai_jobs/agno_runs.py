"""An ERP background job's run of an Agno workflow or agent, by the id the job's code names (docs/agno/erp-jobs.md).

Each run gets its own job note (`ai_agents/run_note.py`): it names the job that runs now and the agent whose ERP rights
the run's ERP calls use, and lasts the run's time limit and NOTE_SPARE_SECONDS more. Only a job of the queue worker
can make one. The AgentOS's address is the site's `hub_agno_url`, which site setup writes when the stack has Agno.
"""

import frappe
from pydantic import BaseModel

from hub_erp.ai_agents.run_note import make_running_job_note
from hub_erp.ai_jobs.types.ai_job_error import AiJobError
from hub_erp.ask_ai.api import URL_KEY
from hub_erp.external_api.agno.client import AgnoAgent, AgnoWorkflow
from hub_erp.external_api.types.agent_reply import AgentReply

NOTE_SPARE_SECONDS = 60


def run_job_workflow(
	workflow: str, message: str | BaseModel, *, agent: str, answer_seconds: float = 300
) -> AgentReply:
	"""Run the workflow `workflow` once, with the ERP rights of `agent`, the agent of its ERP tools."""
	note = make_running_job_note(
		agent, AgnoWorkflow.scopes(workflow), int(answer_seconds) + NOTE_SPARE_SECONDS
	)

	return AgnoWorkflow(_agno_url(), note, workflow, answer_seconds=answer_seconds).run(message)


def ask_job_agent(
	agent: str, question: str, *, output_schema: type[BaseModel] | None = None, answer_seconds: float = 240
) -> AgentReply:
	note = make_running_job_note(agent, AgnoAgent.scopes(agent), int(answer_seconds) + NOTE_SPARE_SECONDS)

	return AgnoAgent(_agno_url(), note, agent, answer_seconds=answer_seconds).ask(
		question, output_schema=output_schema
	)


def _agno_url() -> str:
	url = (frappe.conf.get(URL_KEY) or "").strip().rstrip("/")

	if not url:
		raise AiJobError(
			f"This site is not connected to Agno: its config has no {URL_KEY}. Site setup writes it."
		)

	return url
