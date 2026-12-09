"""TO BE DELETED when Open WebUI goes away, with the AI Job Settings DocType: the switch that picks, for each ERP
background job, Open WebUI or Agno for its AI calls while the company moves its jobs to Agno. An admin flips a job back
in one click, with no deploy (docs/agno/erp-jobs.md).

	if uses_agno():
		reply = run_job_workflow("mail-drafter", EmailInput(...), agent="mail-drafter")
	else:  # TO BE DELETED when Open WebUI goes away: the job's Open WebUI path.
		...
"""

import frappe

from hub_erp.ai_agents.run_note import running_job
from hub_erp.ai_jobs.types.ai_job_error import AiJobError

SETTINGS = "AI Job Settings"
AGNO = "Agno"


def uses_agno() -> bool:
	"""Whether the background job that runs now sends its AI calls to Agno, as its row in AI Job Settings says. A job
	with no row is an error: the company's setup makes the row."""
	job = running_job()

	if not job:
		raise AiJobError("The Open WebUI or Agno switch works only inside a background job.")

	for row in frappe.get_cached_doc(SETTINGS).ai_jobs:
		if row.job == job:
			return row.service == AGNO

	raise AiJobError(f"AI Job Settings has no row for the job {job}. The company's setup makes it.")
