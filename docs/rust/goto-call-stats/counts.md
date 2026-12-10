# What the call-log tools count

What `call_stats`, `queue_stats` and `list_calls` count, and the queue cache behind `queue_stats` and
`agent_stats`. The feature is in [index.md](index.md).

## What each count means

- A call counts once, in the range, day and hour it **started**. GoTo lists a call by when it ended, so a
  range is read up to 12 hours past its end to find calls that started in it and ended later.

- An inbound call is **answered** when a staff line took part in it. GoTo's `callAnswered` is not used: the
  dial plan answers every call at once.
- An inbound call no staff line took is **missed**, **voicemail** or **abandoned in queue** by GoTo's outcome
  for the caller (`MISSED`, `VOICEMAIL`, `LEFT_QUEUE`), and **other unanswered** for any other outcome. So
  inbound = answered + missed + voicemail + abandoned in queue + other unanswered.
- An outbound call is **connected** when GoTo gives it a `callAnswered`. GoTo files a staff-to-staff call as
  outbound.
- **Talk time** runs from `callAnswered` to the end, for answered and connected calls. On an inbound call it
  also holds the time in the menu and the queue.
- **Per staff line**: an inbound call counts for each line that took part, an outbound call for the line
  that placed it.
- In a queue, `ANSWERED` is answered and `ABANDON` abandoned; any other reason is other_left. The wait is
  GoTo's `callerWaitDuration`. A call that went through two queues counts in each.

## The queue cache

The queue of a call is only in its detailed report, one GoTo request per call. A report never changes once
the call ends, so the feature keeps each call's queues, and the missed rings of a queue call, in its database.
The tables are in `rust/crates/goto-call-stats/migrations/`. One ask of `queue_stats` or `agent_stats` reads
at most 300 reports the cache does not hold, and keeps them; `notes` says how many were left. The job
`goto-call-stats.queue-cache` runs as soon as the feature starts and then every 10 minutes: it makes the
tables that are missing, reads the last two hours' calls, and deletes calls older than 13 months, the history
GoTo keeps. The start never waits for the database, and `/health` names a database that does not answer.
Without the database, or when it does not answer, `queue_stats` reads every report from GoTo, and `notes` says
so.

The database is a row of `postgres/databases.tsv`. Copier does not update that file in a company repo, so a
company that has it already adds the row by hand:
`OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL	postgres://goto_call_stats:goto_call_stats@postgres:5432/goto_call_stats`
(a tab between the two). In prod, `just secrets init` makes the URL; an existing `secrets/prod.env` needs it
added with a new password.
