# The ERP runs an agent by name

The ERP runs an agent or a workflow of `hub_erp_agents` ([AI agents](../erp-app/ai-agents.md)) on Agno by its name:
on its schedule, from the **Run Now** button of its AI Agent record, or from a company's own background job. The code
is `hub_erp/ai_agents/runs.py` (the runs), `schedule.py` (the schedule and Run Now), `run_checks.py` (what the ERP
checks first) and `switch.py` (Open WebUI or Agno). The client under it is [the ERP's Agno client](erp-client.md).

```python
from hub_erp.ai_agents.runs import call_agent
from hub_erp.ai_agents.switch import uses_agno

if uses_agno("mail-drafter"):
    reply = call_agent("mail-drafter", EmailInput(...))
    plan = MailResult.model_validate(reply.data)
else:  # TO BE DELETED when Open WebUI goes away: the job's Open WebUI path.
    ...
```

- `call_agent(agent, message)` runs the agent once, inside the background job that runs now. A workflow takes
  `message` as its input, an agent as its question. A pydantic model goes as its JSON, which the AgentOS checks
  against the workflow's `input_schema`. The time limit is 300 seconds for a workflow and 240 for an agent.
- It gives back an `AgentReply` (`external_api/types/agent_reply.py`), the type the Open WebUI client gives: `text`,
  `tools`, `seconds`, and for Agno `data` (the structured answer) and `run_id` (Agno's run, for the log).
- A failure is an `AgnoError` (an `ExternalApiError`) from the run, an `AgentRunError` when the ERP refuses the run
  before it reaches Agno, or a `RunNoteError` outside a background job. Its text is for a log.

The workflow must follow the rules for a workflow the ERP runs: [agno-image/README.md](../../agno-image/README.md#workflows).

## What the ERP checks first

The ERP runs an agent on Agno only when its AI Agent record is there, is `Agno`'s (an entry of `hub_erp_agents`), is
Listed and Enabled, and Runs On says `Agno`, and the site has Agno's address. Otherwise it refuses, and says which.

## The switch (to be deleted)

TO BE DELETED when Open WebUI goes away. While a company moves its agents from Open WebUI to Agno, the **Runs On**
field of each AI Agent record says where the agent runs: `Open WebUI` (the default) or `Agno`.

- `Open WebUI`: the ERP runs nothing of the agent on Agno. Its schedule does not start it, Run Now refuses, and
  `call_agent` refuses. A company job takes its Open WebUI path (`uses_agno(agent)` is False).
- `Agno`: all of these run it on Agno.

A change works from the next run, so an admin goes back to Open WebUI in one click, with no deploy.

## The schedule, Run Now, items and the last run

[The ERP's agent schedule](erp-schedule.md).

## The job note

Each run gets its own [run note](../erp-app/ai-agent-rights/run-note.md), of kind `job`:

| Claim | Value |
| --- | --- |
| `sub` | `job:<the job's method>`. For the schedule and Run Now, `job:hub_erp.ai_agents.runs.run_scheduled`. Agno's own run list names the run's user by it |
| `act.sub` | The agent: the one whose ERP key the run's ERP tools send |
| `scopes` | Run this one agent or workflow (`agents:<agent>:run` or `workflows:<agent>:run`; `workflows:<agent>-items:run` for the items), and read and delete sessions, to poll the run and delete it after |
| `exp` | The run's time limit and 60 seconds more |

- `<the job's method>` is the method of the job that runs now (`running_job()` in `ai_agents/run_note.py`). The
  scheduler runs all its jobs through one wrapper of the framework, so for a job of `scheduler_events` it is the
  method of the job's Scheduled Job Type: the method the hook names.
- Only a job the queue worker runs can make one: the note is made from `frappe.local.job`, which only the framework's
  `execute_job` sets. A web request has none, so a page cannot make a job note.
- Agno checks it as the run's sign-in, and passes it on with each of the agent's ERP calls. The ERP checks it again,
  and the run keeps the agent's own rights: a job note adds no right and takes none away.
- Only the ERP and Agno ever hold it. The model never sees it.

## The stack

- Site setup writes the site config key `hub_agno_url` (`http://agno:7777`) when the stack has Agno
  ([environment keys](../erp-app/environment-keys.md)).
- Agno is a service of the ERP's compose project. The backend, nginx and the `short` and `long` workers reach it on the
  project's internal `agno` network. Agno is not on the default network, so it cannot reach the ERP's database or
  Redis. A run waits up to its time limit, so a company job that calls `call_agent` runs on the `long` queue. A job
  of `scheduler_events` gets the `long` queue only from a `*_long` event (`hourly_long`, `daily_long`, `cron_long`,
  and so on).
- No new secret: the note is signed with the site's key, and Agno checks it with the public key it already has.

## Time limits

The client cancels a run at its time limit. After a cancel, a run can take its time limit, plus the client's cancel
wait (`CANCEL_SECONDS`, 20 s), plus one delete call (`call_seconds`, 30 s). A company job's own
`frappe.enqueue(..., timeout=...)` must cover that for all its runs together. A cancel stops an agent at its next
model turn, but not a code step, so a workflow the ERP calls has no step whose late run harms anything.

## Tests

`ai_agents/__tests__/test_runs.py` runs `call_agent` and `run_scheduled` against a real AgentOS of the pinned Agno
(`external_api/agno/__tests__/lab_agent_os.py`). `test_schedule.py` checks the schedule and Run Now, and
`test_live_agent_call.py` runs the whole path on a real site.
