# Hub Core Rust

One Cargo workspace for the program and SDKs that run next to Chatwoot, Open WebUI and the phone
system. Hub Core is for every company, so nothing here names a company: company values come from
settings.

## Crates

| Crate | What it is |
|---|---|
| `hub-agents` | **The program**, the only binary: `hub-agents serve` runs the six features below side by side, `hub-agents setup` makes Open WebUI match the company's `agents.yaml`, and `hub-agents health` asks a running `serve` how it is |
| `hub-host` (`crates/host`) | What `serve` is built on: starts each feature, restarts a job that fails, keeps the board `/health` reads, and stops on SIGTERM and SIGINT |
| `hub-settings` (`crates/settings`) | Reads settings from the environment (a blank value counts as not set) and starts the logs, traces and metrics |
| `chatwoot` | Chatwoot SDK: contacts, conversations, messages, teams, inboxes, the Platform API |
| `open-webui` | Open WebUI SDK: chats, completions with the live socket, models, groups, users, tool servers, functions, skills, the admin settings |
| `staff-note` | The private note a hand-off leaves in Chatwoot. Web chat and phone post it the same way: the model's words as written, the hidden pair `hub_core_note: transfer`, and a blank note refused |
| `goto` | GoTo SDK: sign-in, web calls (blind transfer), voice admin, channels, subscriptions, call reports |
| `webchat` | Feature: answers the visitors of a Chatwoot website chat with an Open WebUI model, and hands them to staff |
| `clock` | Feature: the clock tool. `POST /clock/open_now` takes a weekly schedule and says, from the real clock, whether it is open now and when it opens next |
| `kb` | Feature: an MCP server with one tool, `search`, over a company's knowledge cards. `kb.yaml` names the store (Qdrant) and the embeddings provider (OpenAI), the only ones built |
| `phone` | Feature: answers a phone call through a voice provider (OpenAI's GPT-Live, the only one built), asks an Open WebUI model for every answer, and writes the call into Chatwoot |
| `calls` | Feature: copies each ended GoTo call into Chatwoot's Phone inbox as a private note, tells staff when a caller who asked for a person is on the phone, gives the conversation to whoever answers, and keeps GoTo's webhook channel alive |
| `desk` | Feature: signs staff in to Chatwoot with ERPNext, puts them in the account and the inboxes, turns hand-off alerts on, and takes out those who may no longer use Chatwoot |
| `setup` | The `setup` command: makes Open WebUI match the company's `agents.yaml` (service accounts, groups, models, tool connections, Python tools, skills, the Hub terminal's connection) and sets the Open WebUI defaults |

A feature is a library crate with one public type (`WebchatFeature`, `PhoneFeature`, `KbFeature`,
`CallsFeature`, `DeskFeature`, `ClockFeature`). Its `start` reads the feature's settings and gives the host what it
makes: routes, background jobs, and the kinds of Open WebUI chat it leaves behind.

## The one program

`hub-agents serve` is one process with two ports and a few background jobs, the way an ASP.NET app
has endpoints and hosted services.

| Port | Setting | Who reaches it | Routes |
|---|---|---|---|
| 8800, public | `OPENWEBUI_HUB_PUBLIC_PORT` | The Cloudflare tunnel, over the edge network | `POST /phone/webhook` (the voice provider's incoming call, signed), `OPTIONS` and `POST /calls/goto/webhook/{secret}` (GoTo, the secret is in the path), `GET /desk/open` and `GET /desk/callback` (staff's browsers), `GET /desk/sign-out-chat` (the sign-out page the ERP loads in a hidden frame) |
| 8801, private | `OPENWEBUI_HUB_PRIVATE_PORT` | The containers on the edge network: Open WebUI, Chatwoot's web and worker | `POST /webchat/chatwoot` (the agent bot), `POST /webchat/tool`, `POST /phone/tool`, `POST /phone/handoff-note`, `POST /clock/open_now`, `/kb/mcp`, `GET /health` |

The routes on 8801 have no password. The tunnel row is a whole host to port 8800, so it can never
reach a route with no password: the public port does not have one.

One Open WebUI account, `hub`, serves web chat and phone; its API key is `OPENWEBUI_HUB_TOKEN` and its
password `OPENWEBUI_HUB_PASSWORD`, which `hub-agents setup` writes. The key is for REST calls. The answers
come over Open WebUI's live socket, which takes a sign-in token and not a key (it accepts a connection
that presents a key and sends it nothing), so the program signs in with the password at every connect and
keeps no token. A start whose sign-in does not work shows in `/health`, naming the variable. One sweep, every ten minutes, deletes the idle chats of both: the titles
`chatwoot:<conversation>` and `call:<key>` keep them apart, and each running feature gives the sweep
its rule (the idle time). A phone call's chat is also deleted when the call ends.

Jobs, all run by the host:

| Job | Feature | Runs |
|---|---|---|
| `hub.chat-sweep` | the program | for ever, every 10 minutes |
| `calls.event-reader` | calls | for ever |
| `calls.call-log`, `calls.catch-up` | calls, only with `OPENWEBUI_CALLS_ENABLED=true` | for ever; the catch-up every `CATCH_UP_EVERY` |
| `calls.channel-keeper` | calls, only with the public address, secret and nickname | for ever, every 10 minutes |
| `desk.sweep` | desk | for ever, every `SWEEP_EVERY` minutes |

### When something fails

- A feature whose required setting is missing or blank is **off**; the others run. The log and
  `/health` name the variable.
- A feature that cannot start now (the phone's department check could not reach GoTo) is tried again
  after 1 second, then twice as long each time, up to 5 minutes. Until it starts, its routes answer 503
  on the private port and 404 on the public one.
- A job that panics, or returns when it should not, is started again after the same growing wait. A
  new copy starts only after the old one has ended, so the call log never runs twice. A job that has
  run for 10 minutes starts its waits again from 1 second.
- A panic in a request is a `500` for that request; a panic in one answer or one phone call ends only
  that one, and a phone call that panics is hung up.
- `/health` always answers 200 while the program runs, so one feature that is off does not make the
  container unhealthy. The body says what each feature and each job is doing and `status` is `ok` or
  `degraded`.
- On SIGTERM (what `docker stop` sends) or SIGINT the program waits up to
  `OPENWEBUI_HUB_DRAIN_SECONDS` for live calls and answers. Both ports keep answering during the
  drain, so a live call still reaches its tools, but a new phone call is refused with 503 and OpenAI
  sends it again. Compose gives it `stop_grace_period: 60s`.

What still stops everything: the process is killed (out of memory, an image update, a server reboot,
a change of any setting, which makes the container again); an abort inside the process (a panic during
a panic, a stack overflow, a failed memory allocation); a leak in one feature using all the memory; a
feature that blocks the async worker threads; a port that cannot be bound at start (exit code 1). If
the `hub` key is removed, web chat and phone both fail, while the rest runs. Do updates outside
office hours.

Do not run two programs with `OPENWEBUI_CALLS_ENABLED=true` (a laptop and the server).

## Settings

A feature's setting is `OPENWEBUI_<FEATURE>_<NAME>`, where the feature is the crate's name (`WEBCHAT`,
`PHONE`, `KB`, `CALLS`, `DESK`, `SETUP`). What the whole program shares is `OPENWEBUI_HUB_<NAME>`.
A shared name (`OPENAI_API_KEY`, `CHATWOOT_*`, `GOTO_*`) is read under that name. A blank value counts
as not set.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_HUB_URL` | Open WebUI's address. Web chat and phone are off without it, or when it is not a valid address; the other features still run |
| `OPENWEBUI_HUB_TOKEN` | API key of the `hub` Open WebUI account, written by `setup`. Web chat and phone are off without it |
| `OPENWEBUI_HUB_PASSWORD` | Password of the same account, written by `setup`. The socket signs in with it. Web chat and phone are off without it; with a wrong one they do not start, and `/health` names the variable |
| `OPENWEBUI_HUB_PUBLIC_PORT` | The public port, `8800` by default |
| `OPENWEBUI_HUB_PRIVATE_PORT` | The private port, `8801` by default |
| `OPENWEBUI_HUB_DRAIN_SECONDS` | How long a stop waits for live calls and answers, `50` by default |

Each feature's settings are on their own page. Open only the one you need.

| Page | What it holds |
|---|---|
| [webchat](docs/webchat.md) | Web chat settings and the web chat hand-off |
| [phone](docs/phone.md) | Phone settings, the warm-up, the handoff note door, and the clock tool |
| [kb](docs/kb.md) | Knowledge search settings and `kb.yaml` |
| [calls](docs/calls.md) | The call log and GoTo settings |
| [desk](docs/desk.md) | Staff sign-in to Chatwoot settings |
| [setup](docs/setup.md) | The `setup` command, `agents.yaml`, skills, and what setup sets in Open WebUI |
| [telemetry](docs/telemetry.md) | Logs, traces and metrics settings |
| [upgrading](docs/upgrading.md) | Upgrading from the five programs |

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

The rules every crate follows are in [CLAUDE.md](../CLAUDE.md). For Rust work, agents also use the
`rust-skills` skill in [.claude/skills/rust-skills/](../.claude/skills/rust-skills/SKILL.md).
