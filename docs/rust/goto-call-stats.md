# goto-call-stats

An MCP server that counts the company's GoTo Connect calls, so a person can ask Claude Desktop for call
reports. Four read-only tools: `call_stats`, `queue_stats`, `list_calls` and `phone_directory`. The counting
is done in the program, so the numbers are exact. The feature is off until the company turns it on.

## Settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_GOTO_CALL_STATS_TOKEN` | The bearer token a caller must send (required). `just secrets init` makes it |
| `OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS` | The public host names the server answers to, separated by commas, such as `hub.example.com` (required). The tunnel passes on the host the caller used. Leaving it blank keeps the feature off |
| `OPENWEBUI_GOTO_CALL_STATS_TIME_ZONE` | The zone of the days and hours, an IANA name such as `America/Chicago`, `UTC` by default |
| `OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL` | The feature's own database, `goto_call_stats`, on the shared Postgres server, for the queue cache. Without it the tools still answer, and `queue_stats` is slow |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PERSONAL_ACCESS_TOKEN`, `GOTO_ACCOUNT_KEY` | Shared names; the same GoTo key as the call log ([calls](calls.md)) (required) |

The key needs the scopes `cr.v1.read`, `users.v1.lines.read` and `voice-admin.v1.read`, which the call log
already needs. Its GoTo user must be an admin. Every 10 minutes the feature reads the scopes the key was
granted, and `/health` names any that are missing.

## Reach it from Claude Desktop

The endpoint is `/goto-call-stats/mcp` on the public port, 8800, so the tunnel reaches it. The `hub.<domain>`
row already sends that whole host to port 8800; a company may give it a host of its own instead
(`hub/cloudflared/cloudflared.just` lists the rows). Put the host in `OPENWEBUI_GOTO_CALL_STATS_ALLOWED_HOSTS`.

Claude Desktop sends a bearer token through `mcp-remote` (Node.js must be installed). In Claude Desktop,
open Settings, Developer, Edit Config, and add the server to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "goto-call-stats": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://hub.example.com/goto-call-stats/mcp",
               "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer <OPENWEBUI_GOTO_CALL_STATS_TOKEN>" }
    }
  }
}
```

Restart Claude Desktop. Give the token only to the people who may see call reports: the reports name staff.

## Tools

Each tool takes local dates in the setting's zone. GoTo's call list takes at most 31 days per ask, so a
longer range is read in parts. Each answer ends with `notes`, which say what the numbers hold and what may be
missing: the last 15 minutes, calls GoTo could not report yet, a range read in parts.

- `call_stats`: counts and talk time, as totals or in rows by day, week, month, weekday, hour, staff line,
  company line or direction. At most 92 days. Staff-to-staff calls are left out unless asked for.
- `queue_stats`: per call queue, offered, answered, abandoned and other_left, the answer rate and the wait.
  Rows per queue, or per queue and day or hour. At most 92 days.
- `list_calls`: single calls, newest first, at most 7 days and 200 calls per answer, with a cursor.
- `phone_directory`: staff lines, company numbers and queues, read at most once an hour.

What each count means:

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
the call ends, so the feature keeps each call's queues in its database. It makes its table when it starts;
the table is in `rust/crates/goto-call-stats/migrations/`. One ask reads at most 300 reports it does not
hold; `notes` says how many were left. The job `goto-call-stats.queue-cache` reads the last two hours'
calls every 10 minutes and deletes calls older than 13 months, the history GoTo keeps. Without the database,
or when it does not answer, `queue_stats` reads every report from GoTo, and `notes` says so.

The database is a row of `postgres/databases.tsv`. Copier does not update that file in a company repo, so a
company that has it already adds the row by hand:
`OPENWEBUI_GOTO_CALL_STATS_DATABASE_URL	postgres://goto_call_stats:goto_call_stats@postgres:5432/goto_call_stats`
(a tab between the two). In prod, `just secrets init` makes the URL; an existing `secrets/prod.env` needs it
added with a new password.

## Limits and privacy

- Every GoTo request of the feature waits its turn: at most 5 a second, half of what GoTo allows a key, so
  the call log keeps room.
- No tool takes an outside number. `list_calls` shows an outside number only by its last 4 digits
  (`•••0142`, or `hidden`); no tool shows a caller-id name, a staff email or a GoTo user key. Company
  numbers, staff line names and extensions, and queue names are shown in full.
- The program never logs a tool's answer or an outside number.
- Every tool only reads; each is marked read-only to the caller.
