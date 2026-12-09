# The ERP's agent schedule

How the ERP starts the agents of `hub_erp_agents` on their schedule and from Run Now, runs their items, and keeps
their last run. The runs themselves, the checks and the switch: [The ERP runs an agent by name](erp-jobs.md).

## Each minute

`hub_erp.ai_agents.schedule.enqueue_due` runs every minute (`scheduler_events` in `hooks.py`). It takes each record
that has a Schedule, is Enabled, Listed, not Paused and runs on Agno. One is due when the cron line's next time after
its Last Scheduled Start (or the record's creation) has come: the rule of the framework's Scheduled Job Type. A missed
time runs once.

- For each due agent it writes Last Scheduled Start and queues `hub_erp.ai_agents.runs.run_scheduled` on the `long`
  queue, with the job id `hub-ai-agent::<agent>` and `deduplicate=True`. So one run of an agent at a time: a run
  still going when the next time comes makes that time pass with no run.
- A site with no Agno address queues nothing and logs one line per due time.
- The framework's Stopped box on this job's Scheduled Job Type stops every agent's schedule at once.
- The job's time limit is one hour (`JOB_SECONDS`), for every input of the run.

**Run Now** on the AI Agent form (System Manager) queues the same job, at once, also for a Paused agent. When a run
of the agent is already queued or running, it says so and queues nothing.

## Items

An entry with `items` (only with a schedule) lists its inputs first. On each run of its schedule or Run Now, the ERP
runs the module's workflow `<agent>-items` with `{}`. It answers `{"items": [...]}`: each item is a dict (sent as
its JSON) or a string. The ERP then runs the agent once for each item, in order. Without `items`: one run with `{}`.

- A failed run of one item goes to the Error Log (title `AI agent <agent>`), and the next item still runs. The ERP
  commits after each run.
- A failed `<agent>-items` run, or an answer of another shape, ends the run there, with its error on the record.
- The items workflow signs in with its own job note, for `<agent>-items`, and the rights of the agent.

## The last run

Each run writes, on the agent's AI Agent record: Last Run (when it ended), Last Outcome (`Completed` or `Failed`),
Last Error (the log text of the failure) and Last Run Id (Agno's run). The record keeps only the last run. The
fields are written alone, not by a save of the record, because its save sets the agent user's Enabled.

A run that a company job starts writes the fields in that job's transaction: a job that fails after it and rolls
back loses them.

