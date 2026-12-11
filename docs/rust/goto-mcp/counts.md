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
The tables are in `rust/crates/goto-mcp/migrations/`. One ask of `agent_stats` reads at most 300 reports
the cache does not hold, and keeps them; `notes` says how many were left. Each report `queue_stats` reads is
kept too. The job `goto-mcp.queue-cache` runs as soon as the feature starts and then every 10 minutes: it
makes the tables that are missing, reads the last two hours' calls, and deletes calls older than 13 months,
the history GoTo keeps. In each pass it also walks back one day at a time over the last 92 days, for up to 5
minutes and at most 1 report a second, so asks keep 4 of the 5 a second. A day it did not finish is read
again in the next pass. When it reaches 92 days back, the cache holds every call `queue_stats` can ask for;
the walk rests for a day and then starts again from the newest day, to fill what a pass missed. The start never waits for the database, and `/health` names a database that does not answer.
Without the database, or when it does not answer, `queue_stats` reads every report from GoTo, and `notes` says
so.

The database is a row of `postgres/databases.tsv`. Copier does not update that file in a company repo, so a
company that has it already adds the row by hand:
`OPENWEBUI_GOTO_MCP_DATABASE_URL	postgres://goto_mcp:goto_mcp@postgres:5432/goto_mcp`
(a tab between the two). In prod, `just secrets init` makes the URL; an existing `secrets/prod.env` needs it
added with a new password.

## queue_stats in parts

A person's Claude cuts a tool call at about 125 seconds (measured on 2026-12-11: every longer call ended
at 125.0 s with "Bad Gateway"). So one `queue_stats` ask reads reports for at most about 60 seconds, 5 at
a time, then answers with what it counted. It counts the inbound calls in the order they started.

- `complete` is true when every call of the range is counted.
- When it is false, `next_cursor` holds the place, and the first note says
  "Partial: N of M calls counted. Call queue_stats again with cursor=... to continue." The next ask, with
  the same `from`, `to`, `group_by` and `queue` and that `cursor`, counts the calls after it. A cursor given
  with another ask is refused.
- Each part's rows count only its own calls. The caller adds the parts: the counts add up, `answer_rate` is
  answered / offered of the sums, and `wait_seconds_max` is the largest.
- This works without the cache too: the cursor, not the cache, holds the place. With the cache, the calls
  of earlier asks and of the background walk are counted without a GoTo request, so most ranges answer in
  one part.
