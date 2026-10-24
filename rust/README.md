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

The other programs (`calls`, `desk`, `setup`) are added as they are built.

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
