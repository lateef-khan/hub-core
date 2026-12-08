# An ERP job calls Agno

An ERP background job, such as a company's mail drafter, runs an Agno workflow or asks an Agno agent by its id. The id
is written in the job's code. The code is `hub_erp/ai_jobs/`. The client under it is [the ERP's Agno client](erp-client.md).

```python
from hub_erp.ai_jobs.agno_runs import ask_job_agent, run_job_workflow
from hub_erp.ai_jobs.switch import uses_agno

if uses_agno():
    reply = run_job_workflow("mail-drafter", EmailInput(...), agent="mail-drafter")
    plan = MailResult.model_validate(reply.data)
else:  # TO BE DELETED when Open WebUI goes away: the job's Open WebUI path.
    ...
```

- `run_job_workflow(workflow, message, *, agent, answer_seconds=300)` runs the workflow once. `message` is a string or
  a pydantic model, sent as its JSON, which the AgentOS checks against the workflow's `input_schema`.
- `ask_job_agent(agent, question, *, output_schema=None, answer_seconds=240)` asks the agent once.
- Both give back an `AgentReply` (`external_api/types/agent_reply.py`), the type the Open WebUI client gives: `text`,
  `tools`, `seconds`, and for Agno `data` (the structured answer) and `run_id` (Agno's run, for the log).
- Every failure is an `AgnoError`, an `ExternalApiError`, or an `AiJobError` (not in a job, no row, no address), or a
  `RunNoteError` (not in a job). Its text is for a log.

The workflow must follow the rules for a workflow the ERP runs: [agno-image/README.md](../../agno-image/README.md#workflows).

## The job note

Each run gets its own [run note](../erp-app/ai-agent-rights/run-note.md), of kind `job`:

| Claim | Value |
| --- | --- |
| `sub` | `job:<the job's method>`, such as `job:acme_custom.mail.run.run`. Agno's own run list names the run's user by it |
| `act.sub` | `agent`: the agent whose ERP key the run's ERP tools send. A workflow's run note names one agent |
| `scopes` | Run this one agent or workflow (`agents:<id>:run` or `workflows:<id>:run`), and read and delete sessions, to poll the run and delete it after |
| `exp` | The run's time limit and 60 seconds more |

- `<the job's method>` is the method of the job that runs now (`running_job()` in `ai_agents/run_note.py`, which the
  switch uses too). The scheduler runs all its jobs through one wrapper of the framework, so for a job of
  `scheduler_events` it is the method of the job's Scheduled Job Type: the method the hook names.
- Only a job the queue worker runs can make one: the note is made from `frappe.local.job`, which only the framework's
  `execute_job` sets. A web request has none, so a page cannot make a job note.
- Agno checks it as the run's sign-in, and passes it on with each of the agent's ERP calls. The ERP checks it again,
  and the run keeps the agent's own rights: a job note adds no right and takes none away.
- Only the ERP and Agno ever hold it. The model never sees it.

## The switch (to be deleted)

TO BE DELETED when Open WebUI goes away. While a company moves its jobs from Open WebUI to Agno, **AI Job Settings**
(a Desk setting, `System Manager`) has one row per background job that makes AI calls:

| Field | What it is |
| --- | --- |
| Job | The job's method: the dotted path of its function. For a job of `scheduler_events`, the method its hook names |
| Service | `Open WebUI` (the default) or `Agno` |

`uses_agno()` reads the row of the job that runs now. A job with no row is an error: the company's setup makes the row
with `ensure_document`. A change works from the job's next run, so an admin goes back to Open WebUI in one click, with
no deploy. Only the service is a setting: the agent and workflow ids are in the job's code.

## The stack

- Site setup writes the site config key `hub_agno_url` (`http://agno:7777`) when the stack has the company's
  `agno/agents/` ([environment keys](../erp-app/environment-keys.md)). With no address, a call is an `AiJobError`.
- The ERP's long queue worker is on the stack's private `ask-ai` network with Agno, as the backend is. The short queue
  worker is not, so a job that calls Agno runs on the `long` queue. A job of `scheduler_events` gets the `long` queue
  only from a `*_long` event (`hourly_long`, `daily_long`, `cron_long`, and so on): the others go to the default
  queue, which the short queue worker also takes.
- No new secret: the note is signed with the site's key, and Agno checks it with the public key it already has.

## Time limits

`answer_seconds` limits the run: the client cancels it then. The job's own `frappe.enqueue(..., timeout=...)` must be
longer than all its runs together. After a cancel, a run can take its `answer_seconds`, plus the client's cancel wait
(`CANCEL_SECONDS`, 20 s), plus one delete call (`call_seconds`, 30 s), so the job's timeout must cover that too. A
cancel stops an agent at its next model turn, but not a code step, so a workflow the ERP calls has no step whose late
run harms anything.
