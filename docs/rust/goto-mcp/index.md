# goto-mcp

An MCP server that counts the company's GoTo Connect calls, so a person can ask Claude (claude.ai, Desktop or
mobile) for call reports. Six read-only tools: `call_stats`, `queue_stats`, `list_calls`, `phone_directory`, and
`queue_callers` and `agent_stats` for the Queue caller and Agent performance boards of GoTo's Contact Center
analytics. The counting is done in the program, so the numbers are exact. The feature is off until the company
turns it on.

## Settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_GOTO_MCP_ALLOWED_HOSTS` | The feature's own public host, the one behind Cloudflare Access, such as `call-stats.example.com` (required; more than one is separated by commas). The tunnel passes on the host the caller used, so a call on any other host is refused. Leaving it blank keeps the feature off |
| `OPENWEBUI_GOTO_MCP_TOKEN` | Optional. When set, a caller must also send it as a bearer token. A Claude custom connector cannot send one, so leave it empty for people; it is for another client |
| `OPENWEBUI_GOTO_MCP_TIME_ZONE` | The zone of the days and hours, an IANA name such as `America/Chicago`, `UTC` by default |
| `OPENWEBUI_GOTO_MCP_DATABASE_URL` | The feature's own database, `goto_mcp`, on the shared Postgres server, for the queue cache. Without it the tools still answer, and `queue_stats` is slow |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PERSONAL_ACCESS_TOKEN`, `GOTO_ACCOUNT_KEY` | Shared names; the same GoTo key as the call log ([calls](../calls.md)) (required) |

The key needs the scopes `cr.v1.read`, `users.v1.lines.read` and `voice-admin.v1.read`, which the call log
already needs. Its GoTo user must be an admin. Every 10 minutes the feature reads the scopes the key was
granted, and `/health` names any that are missing.

`queue_callers` and `agent_stats` also need two Contact Center scopes and GoTo's Contact Center licence:
[contact-center.md](contact-center.md).

## Reach it from Claude

On a host of its own behind Cloudflare Access, as a Claude custom connector: [connect.md](connect.md) has
the Access app, the tunnel row and each person's steps.

## Tools

Each tool takes local dates in the setting's zone. GoTo's call list takes at most 31 days per ask, so a
longer range is read in parts. Each answer ends with `notes`, which say what the numbers hold and what may be
missing: the last 15 minutes, calls GoTo could not report yet, calls whose report GoTo sent in a shape that could not be read, a range
read in parts.

- `call_stats`: counts and talk time, as totals or in rows by day, week, month, weekday, hour, staff line,
  company line or direction. At most 92 days. Staff-to-staff calls are left out unless asked for.
- `queue_stats`: per call queue, offered, answered, abandoned and other_left, the answer rate and the wait.
  Rows per queue, or per queue and day or hour. At most 92 days. Answers in parts with a cursor
  ([counts.md](counts.md#queue_stats-in-parts)). For the numbers of GoTo's own queue board, `queue_callers` is
  faster.
- `list_calls`: single calls, newest first, at most 7 days and 200 calls per answer, with a cursor.
- `phone_directory`: staff lines, company numbers and queues, read at most once an hour.
- `queue_callers`: the Queue caller board. Rows per queue, per day or per hour of each day, every queue
  together, and totals. Filters by queue or agent. `list_callers` also lists each caller, newest first, 200 per
  answer with a cursor. At most 92 days.
- `agent_stats`: the Agent performance board, one row per agent. At most 14 days: GoTo gives one day of agent
  states per request.

What each count means, and the queue cache: [counts.md](counts.md). What the numbers of `queue_callers` and
`agent_stats` mean: [contact-center.md](contact-center.md).

## Limits and privacy

- Every GoTo request of the feature waits its turn: at most 5 a second, half of what GoTo allows a key, so
  the call log keeps room. Asks that run at the same time share these 5. The Contact Center reports allow far fewer ([contact-center.md](contact-center.md#limits)).
- No tool takes an outside number. `list_calls` and `queue_callers` show an outside number only by its last 4
  digits (`•••0142`, or `hidden`); no tool shows a caller-id name, a staff email or a GoTo user key. Company
  numbers, staff line and agent names, extensions, and queue names are shown in full.
- The program never logs a tool's answer or an outside number.
- Every tool only reads; each is marked read-only to the caller.
