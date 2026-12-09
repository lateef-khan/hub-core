# Hub Core Rust

One Cargo workspace for the program and SDKs that run next to Chatwoot, Open WebUI and the phone
system. Hub Core is for every company, so nothing here names a company: company values come from
settings.

## Crates

| Crate | What it is |
|---|---|
| `hub-agents` | **The program**, the only binary: `hub-agents serve` runs the seven features below side by side, `hub-agents setup` makes Open WebUI match the company's `agents.yaml`, and `hub-agents health` asks a running `serve` how it is |
| `hub-host` (`crates/host`) | What `serve` is built on: starts each feature, restarts a job that fails, keeps the board `/health` reads, and stops on SIGTERM and SIGINT |
| `hub-settings` (`crates/settings`) | Reads settings from the environment (a blank value counts as not set) and starts the logs, traces and metrics |
| `hub-mcp` (`crates/mcp`) | The HTTP side every MCP feature shares: streamable HTTP at `/mcp`, the host names it answers to, and the bearer token |
| `chatwoot` | Chatwoot SDK: contacts, conversations, messages, teams, inboxes, the Platform API |
| `open-webui` | Open WebUI SDK: chats, completions with the live socket, models, groups, users, tool servers, functions, skills, the admin settings |
| `agno` | Agno SDK: runs an agent or a workflow of the Hub's AgentOS in a session, signed with the program's own key; nothing uses it yet ([docs/rust/agno.md](../docs/rust/agno.md)) |
| `staff-note` | The private note a hand-off leaves in Chatwoot. The chats and phone post it the same way: the model's words as written, the hidden pair `hub_core_note: transfer`, and a blank note refused |
| `goto` | GoTo SDK: sign-in, web calls (blind transfer), voice admin, channels, subscriptions, call reports, account users |
| `inbox-file` | The company's inbox file (`chatwoot/inboxes.tsv`): reads it, and finds each listed inbox in Chatwoot by its name |
| `chat` | Feature: answers the people who write in the company's chat inboxes, each with its own Open WebUI model, and hands them to staff |
| `clock` | Feature: the clock tool. `POST /clock/open_now` takes a weekly schedule and says, from the real clock, whether it is open now and when it opens next |
| `kb` | Feature: an MCP server with one tool, `search`, over a company's knowledge cards. `kb.yaml` names the store (Qdrant) and the embeddings provider (OpenAI), the only ones built |
| `phone` | Feature: answers a phone call through a voice provider (OpenAI's GPT-Live, the only one built), asks an Open WebUI model for every answer, and writes the call into Chatwoot |
| `calls` | Feature: copies each ended GoTo call into the company's phone inbox as a private note, tells staff when a caller who asked for a person is on the phone, gives the conversation to whoever answers, and keeps GoTo's webhook channel alive |
| `goto-call-stats` | Feature: an MCP server that counts the company's GoTo calls for reports in Claude, with four read-only tools; its queue cache is in Postgres ([docs/rust/goto-call-stats/](../docs/rust/goto-call-stats/index.md)) |
| `desk` | Feature: signs staff in to Chatwoot with the ERP, puts them in the account and the company's inboxes, turns hand-off alerts on, and takes out those who may no longer use Chatwoot |
| `setup` | The `setup` command: makes Open WebUI match the company's `agents.yaml` (service accounts, groups, models, tool connections, Python tools, skills, the Hub terminal's connection) and sets the Open WebUI defaults |

A feature is a library crate with one public type (`ChatFeature`, `PhoneFeature`, `KbFeature`,
`CallsFeature`, `DeskFeature`, `ClockFeature`). Its `start` reads the feature's settings and gives the host what it
makes: routes, background jobs, and the kinds of Open WebUI chat it leaves behind.

## The one program

`hub-agents serve` is one process with two ports: 8800 is public (the Cloudflare tunnel) and 8801 is
private (Open WebUI and Chatwoot on the edge network). The host also runs a few background jobs. A
feature whose required setting is missing is off, and the others run; `/health` names the variable.

A feature's setting is `OPENWEBUI_<FEATURE>_<NAME>`, where the feature is the crate's name. What the
whole program shares is `OPENWEBUI_HUB_<NAME>`. A blank value counts as not set.

## Pages

Each feature's settings and how it works are in Hub Core's top-level `docs/` folder. Start at
[docs/rust/index.md](../docs/rust/index.md) and open only the page you need.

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

The rules every crate follows are in [docs/conventions/rust.md](../docs/conventions/rust.md). For Rust work, agents also use the
`rust-skills` skill in [.claude/skills/rust-skills/](../.claude/skills/rust-skills/SKILL.md).
