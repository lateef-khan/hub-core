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

The other programs (`sideband`, `calls`, `desk`, `setup`) are added as they are built.

## glue settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_GLUE_URL` | Open WebUI's address (required) |
| `OPENWEBUI_GLUE_TOKEN` | API key of the Open WebUI account the program asks as (required) |
| `OPENWEBUI_GLUE_MODEL` | The Open WebUI model that answers visitors (required) |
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
