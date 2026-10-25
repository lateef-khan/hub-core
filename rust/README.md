# Hub Core Rust

One Cargo workspace for the programs and SDKs that run next to Chatwoot, Open WebUI and the phone
system. Hub Core is for every company, so nothing here names a company: company values come from
settings.

## Crates

| Crate | What it is |
|---|---|
| `hub-settings` (`crates/settings`) | Reads a program's settings from the environment; a missing setting stops the program and names the variable |
| `chatwoot` | Chatwoot SDK: contacts, conversations, messages, teams, inboxes, the Platform API, office hours |
| `open-webui` | Open WebUI SDK: chats, completions with the live socket, models, groups, users, tool servers, functions |
| `goto` | GoTo SDK: sign-in, web calls (blind transfer), voice admin, channels, subscriptions, call reports |
| `glue` | Program: answers Chatwoot website visitors with an Open WebUI model, and hands them to staff |
| `kb` | Program: an MCP server with one tool, `search`, over a company's knowledge cards in Qdrant |
| `sideband` | Program: serves a GPT-Live phone call, asks an Open WebUI model for every answer, and writes the call into Chatwoot |
| `calls` | Program: copies each ended GoTo call into Chatwoot's Phone inbox as a private note, tells staff when a caller who asked for a person is on the phone, gives the conversation to whoever answers, and keeps GoTo's webhook channel alive |
| `desk` | Program: signs staff in to Chatwoot with ERPNext, puts them in the account and the inboxes, turns hand-off alerts on, and takes out those who may no longer use Chatwoot |
| `setup` | Program: makes Open WebUI match the company's `agents.yaml` (service accounts, groups, models, tool connections, Python tools) |

## glue settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_GLUE_URL` | Open WebUI's address (required) |
| `OPENWEBUI_GLUE_TOKEN` | API key of the Open WebUI account the program asks as (required) |
| `OPENWEBUI_GLUE_MODEL` | The Open WebUI model that answers visitors (required) |
| `OPENWEBUI_GLUE_WEBSITE_INBOX` | The id of the Chatwoot Web chat inbox (required); glue answers only that inbox and ignores the events of every other inbox the agent bot is in |
| `OPENWEBUI_GLUE_HOURS_INBOX` | The Chatwoot inbox whose working hours are the office hours; without it the office is always open |
| `OPENWEBUI_GLUE_CHAT_IDLE_MINUTES` | A chat idle for longer than this is deleted by the sweep, `60` by default |
| `OPENWEBUI_GLUE_ANSWER_WAIT_SECONDS` | How long one answer may take before the visitor gets the "something went wrong" text, `120` by default |
| `OPENWEBUI_GLUE_PORT` | Port of the web server, `8787` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to read the history and teams and to change contacts (required) |
| `CHATWOOT_BOT_TOKEN` | The agent bot's token, to post answers and to hand a chat to staff (required) |

Chatwoot's agent bot posts to `POST /chatwoot`. The Open WebUI tool posts `{ chat_id, name, args }`
to `POST /tool`. Both are for the private network only.

## kb settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_KB_CONFIG` | Path of the YAML file that says where the cards are and how to read them (required) |
| `OPENWEBUI_KB_PORT` | Port of the MCP server, `8791` by default; the endpoint is `/mcp` |
| `OPENWEBUI_KB_TOKEN` | When set, a caller must send it as a bearer token |
| `OPENWEBUI_KB_ALLOWED_HOSTS` | Host names the server answers to, with port, separated by commas, such as `kb:8791`. Only loopback names are answered until it is set |
| `QDRANT_API_KEY`, `OPENAI_API_KEY` | Shared names; the keys of the card store and of the embeddings (required) |

`qdrant.url` in the YAML file is Qdrant's gRPC address (port 6334), not the REST one.

## sideband settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_SIDEBAND_URL` | Open WebUI's address (required) |
| `OPENWEBUI_SIDEBAND_TOKEN` | API key of the Open WebUI account the program asks as (required) |
| `OPENWEBUI_SIDEBAND_MODEL` | The Open WebUI model that answers callers (required) |
| `OPENWEBUI_SIDEBAND_WEBHOOK_SECRET` | OpenAI's signing secret for the incoming-call webhook, `whsec_...` (required) |
| `OPENWEBUI_SIDEBAND_PHONE_FILE` | Path of the company's `voice/phone.yaml` (required) |
| `OPENWEBUI_SIDEBAND_INSTRUCTIONS_FILE` | Path of the file that tells the voice what to be (required) |
| `OPENWEBUI_SIDEBAND_GREETING_FILE` | Path of the file that holds what the voice says first (required) |
| `OPENWEBUI_SIDEBAND_FALLBACK_NUMBER` | The number written to Chatwoot for a caller whose own does not come through, such as `+12015550100` (required) |
| `OPENWEBUI_SIDEBAND_ANSWER_WAIT_SECONDS` | How long one answer may take before the caller is told it failed, `120` by default |
| `OPENWEBUI_SIDEBAND_WEBHOOK_PORT` | Port of the incoming-call webhook, `8792` by default; the endpoint is `/webhook` |
| `OPENWEBUI_SIDEBAND_TOOL_PORT` | Port of the tools the model calls, `8790` by default; the endpoint is `/tool` |
| `OPENAI_API_KEY` | Shared name; the key that accepts and ends calls (required) |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID`, `CHATWOOT_ADMIN_TOKEN` | Shared names; where Chatwoot is, and an administrator's token (required) |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PAT`, `GOTO_ACCOUNT_KEY` | Shared names; GoTo's keys, needed only when `transfer.mode` is `goto` |

`voice/phone.yaml` names the Chatwoot inboxes, who puts a call through to staff, and where:

```yaml
chatwoot:
  phone_inbox: 2   # where the calls are written
  hours_inbox: 1   # whose working hours are the office hours
transfer:
  mode: goto       # goto: the program transfers the bridge's GoTo web call; sip-refer: OpenAI refers it
  test_target: ""  # optional; while set, every transfer goes to this extension
departments:       # the model picks one by name; operator is where the others go
  sales: "1101"
  operator: "1107"
call_chat_idle_minutes: 60   # optional
```

In mode `goto` the program checks at start that every department's extension exists at GoTo,
and stops, naming the department, when one does not: GoTo answers a transfer to a missing
extension with success, and the caller is lost. Nobody is put through while the office is
closed.

`test-caller` is a dev tool, not part of the image: a scripted caller that opens a direct
GPT-Live session and plays recorded lines (`tests/audio/*.pcm`, PCM16 at 24 kHz) into the same
call code. The lines in `tests/audio` are `price` ("how much was that again"), `person` ("can I talk to a person") and `bye` ("no, that's all, thanks, bye"). The first line, `console`, which names a machine, is not kept in the repository: it is recorded at the release test pass with a placeholder model ("x80") and put in `OPENWEBUI_TEST_CALLER_AUDIO_DIR`. It uses the program's settings, plus `OPENWEBUI_TEST_CALLER_SCRIPTS` (such as
`console,price,person;console,bye`, one call per script), `OPENWEBUI_TEST_CALLER_AUDIO_DIR` and
`OPENWEBUI_TEST_CALLER_CALLS`. It talks to the real model and to OpenAI.

Only the webhook (`POST /webhook`) faces the internet; it refuses a request whose OpenAI
signature is wrong. The tools (`POST /tool`, body `{ chat_id, name, args }`) are for the private
network only.

## calls settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_CALLS_PHONE_INBOX_ID` | The Chatwoot inbox that holds the phone calls (required) |
| `OPENWEBUI_CALLS_ENABLED` | `true` turns the call log on: ended calls are copied into Chatwoot. `false` by default, so a test setup never copies real calls. Only one program may run the call log at a time |
| `OPENWEBUI_CALLS_WEBHOOK_SECRET` | A long random value in the webhook path `/goto/webhook/<secret>`. Without it every post is refused with 404 |
| `OPENWEBUI_CALLS_PUBLIC_URL` | This program's public https address, such as `https://hub.example.test`. With the secret and the nickname it turns the channel job on |
| `OPENWEBUI_CALLS_CHANNEL_NICKNAME` | The name of this program's GoTo channel. The job deletes every channel with this nickname and another address, and makes the channel when none is left |
| `OPENWEBUI_CALLS_FALLBACK_TEAM_ID` | The Chatwoot team a ring note mentions when nobody's own line rings and the conversation has no team |
| `OPENWEBUI_CALLS_CATCH_UP_EVERY` | How often the catch-up looks for calls the live events missed, `10m` by default. Write a unit: `10m`, `2h` |
| `OPENWEBUI_CALLS_CATCH_UP_WINDOW` | How far back each catch-up pass looks, `2h` by default. Keep it longer than `CATCH_UP_EVERY`, so a call GoTo reports late is still in the next pass |
| `OPENWEBUI_CALLS_CATCH_UP_FROM` | A UTC time such as `2026-09-01T00:00:00Z`. The first pass after a start begins there, for a backfill; the passes after it look back the window. Remove it when the backfill is done: while it is set, every start re-checks every call since then |
| `OPENWEBUI_CALLS_REPORT_WAITS` | Waits before each new try at a report GoTo does not have yet, separated by commas, `30s,60s,60s` by default |
| `OPENWEBUI_CALLS_RESOLVE_WAITS` | Waits before each new try at resolving a conversation the copy made, `1s,5s` by default |
| `OPENWEBUI_CALLS_TIME_ZONE` | The zone every note's time is shown in, an IANA name such as `America/Chicago`, `UTC` by default |
| `OPENWEBUI_CALLS_PORT` | Port of the web server, `8793` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token: reads, makes the caller's contact and conversation, and finds the staff member behind a phone line (required) |
| `CHATWOOT_BOT_TOKEN` | Shared name; the agent bot's token: posts the notes and gives a conversation to staff (required) |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PERSONAL_ACCESS_TOKEN`, `GOTO_ACCOUNT_KEY` | Shared names; the GoTo OAuth client (with the Personal Access Token grant), the token, and the account whose calls are copied (required) |

GoTo posts call events to `POST /goto/webhook/<secret>` (and checks it with `OPTIONS` before it makes a
channel), so the route must be reachable from the internet; nothing else is public. A post the program
takes in is answered at once; the work happens off the request. The webhook address holds the secret, so
the program never logs it.

## desk settings

`desk` signs staff in to Chatwoot with ERPNext. Chatwoot sends a signed-out person to
`GET /desk/open` (set `HUB_LOGIN_URL` to it); ERPNext sends them back to `GET /desk/callback`;
they land in Chatwoot with a one-time sign-in link. Both routes are for the public internet.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_DESK_ERP_URL` | ERPNext's address (required) |
| `OPENWEBUI_DESK_ERP_PUBLIC_URL` | The address a browser reaches ERPNext at, when `OPENWEBUI_DESK_ERP_URL` is one only the containers can reach; the sign-in page the browser is sent to uses it. Blank means the same address |
| `OPENWEBUI_DESK_CLIENT_ID`, `OPENWEBUI_DESK_CLIENT_SECRET` | The ERPNext OAuth client staff sign in with: grant `Authorization Code`, scopes `all openid`, redirect `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ROLE` | The ERPNext role that gives access to Chatwoot; the same role the sweep checks (required) |
| `OPENWEBUI_DESK_PUBLIC_URL` | Where staff reach this program from outside, such as `https://desk.example.com`; the redirect URI is `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ERP_API_KEY`, `OPENWEBUI_DESK_ERP_API_SECRET` | An ERPNext API user that may read `User`; the sweep uses it (required) |
| `OPENWEBUI_DESK_CHAT_INBOX`, `OPENWEBUI_DESK_PHONE_INBOX`, `OPENWEBUI_DESK_WEBSITE_INBOX` | Chatwoot inboxes new staff are put in; one left blank is skipped |
| `OPENWEBUI_DESK_SWEEP_EVERY` | Minutes between two sweeps, `5` by default; the first runs at start |
| `OPENWEBUI_DESK_PORT` | Port of the web server, `8794` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to list the members and to put users in inboxes (required) |
| `CHATWOOT_PLATFORM_TOKEN` | Shared name; the Platform App's token, to make users, put them in the account and make sign-in links (required) |

A person who signs in is linked to the Chatwoot user with their email (made if there is none). The
link is two custom attributes on that user, `hub_erp_user` and `hub_desk_ready`; there is no
database. At start the program puts linked users in the inboxes and turns the hand-off alerts on
for every member once. The sweep takes a linked user out of the account when their ERPNext user is
off, missing, or no longer holds the role. Members the program did not link are left alone.

## setup settings

`setup` runs once, on demand, and is safe to run again: it finds every item by name and writes only
what differs. An item that fails is logged and skipped; the exit status is then 1. Standard output
holds only `OPENWEBUI_<ACCOUNT>_TOKEN=<key>` lines, one for each service account; everything else is
on standard error. The service accounts go in a `Service accounts` group, the only group setup lets
make API keys.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_SETUP_URL` | Open WebUI's address (required) |
| `OPENWEBUI_SETUP_TOKEN` | An administrator's API key (required) |
| `OPENWEBUI_SETUP_AGENTS` | Path of the company's `agents.yaml` (required); prompt files are named relative to its folder |
| `OPENWEBUI_SETUP_HUB_DIR` | Hub Core's Open WebUI folder (required); `tools/*.py` are Python tools and `filters/*.py` are filters that apply to every model |
| `OPENWEBUI_SETUP_COMPANY_TOOLS` | The company's own Python tools, `*.py`; blank means none |
| `OPENWEBUI_SETUP_LOGO` | The brand logo, a PNG, JPEG, GIF or WebP file; it becomes the picture of every agent model and is updated when the file changes. An SVG, or any other type, stops the program (Open WebUI refuses SVG pictures and turns an invalid one into no picture). Blank leaves Open WebUI's default picture |

A header of a server in `agents.yaml` names the environment variable that holds its value; a missing
one stops the program.

```yaml
base_model: <provider model id>     # hidden record, granted to every group
servers:
  <id>: { url: <mcp url>, headers: { <Header>: <ENV_NAME> } }
service_accounts: [glue, sideband]
agents:
  <agent>:
    model: <id>
    name: <shown name>
    prompt: <file>
    groups: [<role>]                # one Open WebUI group per role, named like it
    tools: { <server>: [<tool>] }   # one connection <server>-<agent>, filtered to these tools
    python_tools: [<id>]
```

## Telemetry settings (every program)

Every program starts its logs, traces and metrics through `hub_settings::telemetry::Telemetry`. Logs
go to the console. Traces and metrics go over OTLP/HTTP and are off unless the endpoint is set. These
are the OpenTelemetry names, shared by every program (and by Open WebUI):

| Setting | Meaning |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Where to send traces and metrics, such as Grafana Cloud's OTLP gateway (`https://otlp-gateway-<zone>.grafana.net/otlp`). Blank or missing turns them off |
| `OTEL_BASIC_AUTH_USERNAME`, `OTEL_BASIC_AUTH_PASSWORD` | The sign-in, sent as an `Authorization: Basic` header; for Grafana Cloud the instance id and an access token. Open WebUI reads the same two names. The password is a secret; never logged |
| `OTEL_EXPORTER_OTLP_HEADERS` | Instead of the pair, a ready header such as `Authorization=Basic%20<base64>`; it wins over the pair |
| `OTEL_SERVICE_NAME` | The service name in the traces; the program's name (`glue`, `kb`, ...) by default |

Each program's HTTP server also records every request as a span and as the metrics
`http_server_requests` and `http_server_request_duration_ms`.

## Build and test

Run these in this folder:

```sh
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

On a machine with little free memory, add `-j 2` to `cargo clippy` and `cargo test`. CI runs the
same three commands.

## Rules

The rules every crate follows are in [CLAUDE.md](../CLAUDE.md).
