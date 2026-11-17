# calls settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_CALLS_PHONE_INBOX_ID` | The Chatwoot inbox that holds the phone calls (required). In the ops kit, set `OPENWEBUI_DESK_PHONE_INBOX` in `secrets/<env>.env` instead (the id of an inbox the company makes in Chatwoot); compose passes that one value here, and a value set under this name in the secrets file is ignored |
| `OPENWEBUI_CALLS_ENABLED` | `true` turns the call log on: ended calls are copied into Chatwoot. `false` by default, so a test setup never copies real calls. Only one program may run the call log at a time |
| `OPENWEBUI_CALLS_WEBHOOK_SECRET` | A long random value in the webhook path `/goto/webhook/<secret>`. Without it every post is refused with 404 |
| `OPENWEBUI_CALLS_PUBLIC_URL` | This feature's public https address, which must end in `/calls`, such as `https://hub.example.test/calls`. Any other path turns the feature off, and `/health` names this variable. With the secret and the nickname it turns the channel job on |
| `OPENWEBUI_CALLS_CHANNEL_NICKNAME` | The name of this program's GoTo channel. The job deletes every channel with this nickname and another address, and makes the channel when none is left |
| `OPENWEBUI_CALLS_FALLBACK_TEAM_ID` | The Chatwoot team a ring note mentions when nobody's own line rings and the conversation has no team |
| `OPENWEBUI_CALLS_CATCH_UP_EVERY` | How often the catch-up looks for calls the live events missed, `10m` by default. Write a unit: `10m`, `2h` |
| `OPENWEBUI_CALLS_CATCH_UP_WINDOW` | How far back each catch-up pass looks, `2h` by default. Keep it longer than `CATCH_UP_EVERY`, so a call GoTo reports late is still in the next pass |
| `OPENWEBUI_CALLS_CATCH_UP_FROM` | A UTC time such as `2026-09-01T00:00:00Z`. The first pass after a start begins there, for a backfill; the passes after it look back the window. Remove it when the backfill is done: while it is set, every start re-checks every call since then |
| `OPENWEBUI_CALLS_REPORT_WAITS` | Waits before each new try at a report GoTo does not have yet, separated by commas, `30s,60s,60s` by default |
| `OPENWEBUI_CALLS_RESOLVE_WAITS` | Waits before each new try at resolving a conversation the copy made, `1s,5s` by default |
| `OPENWEBUI_CALLS_TIME_ZONE` | The zone every note's time is shown in, an IANA name such as `America/Chicago`, `UTC` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token: reads, makes the caller's contact and conversation, and finds the staff member behind a phone line (required) |
| `CHATWOOT_BOT_TOKEN` | Shared name; the agent bot's token: posts the notes and gives a conversation to staff (required) |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PERSONAL_ACCESS_TOKEN`, `GOTO_ACCOUNT_KEY` | Shared names; the GoTo OAuth client (with the Personal Access Token grant), the token, and the account whose calls are copied (required) |

GoTo posts call events to `POST /calls/goto/webhook/<secret>` on the public port (and checks it with
`OPTIONS` before it makes a channel), so the route must be reachable from the internet. A post the program
takes in is answered at once; the work happens off the request. The webhook address holds the secret, so
the program never logs it.
