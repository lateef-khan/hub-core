# The one program

`hub-agents serve` is one process with two ports and a few background jobs, the way an ASP.NET app
has endpoints and hosted services.

## Ports

| Port | Setting | Who reaches it | Routes |
|---|---|---|---|
| 8800, public | `OPENWEBUI_HUB_PUBLIC_PORT` | The Cloudflare tunnel, over the edge network | `POST /phone/webhook` (the voice provider's incoming call, signed), `OPTIONS` and `POST /calls/goto/webhook/{secret}` (GoTo, the secret is in the path), `GET /desk/open` and `GET /desk/callback` (staff's browsers), `GET /desk/sign-out-chat` (the sign-out page the ERP loads in a hidden frame), `/goto-mcp/mcp` (a person's Claude, on its own host behind Cloudflare Access) |
| 8801, private | `OPENWEBUI_HUB_PRIVATE_PORT` | The containers on the edge network: Open WebUI, Chatwoot's web and worker | `POST /chat/chatwoot` (the agent bot), `POST /chat/tool`, `POST /phone/tool`, `POST /phone/handoff-note`, `POST /clock/open_now`, `/kb/mcp`, `GET /health` |

The routes on 8801 have no password. The tunnel row is a whole host to port 8800, so it can never
reach a route with no password: the public port does not have one.

One Open WebUI account, `hub`, serves the chats and phone; its API key is `OPENWEBUI_HUB_TOKEN` and its
password `OPENWEBUI_HUB_PASSWORD`, which `hub-agents setup` writes. The key is for REST calls. The answers
come over Open WebUI's live socket, which takes a sign-in token and not a key (it accepts a connection
that presents a key and sends it nothing), so the program signs in with the password at every connect and
keeps no token. A start whose sign-in does not work shows in `/health`, naming the variable. One sweep, every ten minutes, deletes the idle chats of both: the titles
`chatwoot:<conversation>` and `call:<key>` keep them apart, and each running feature gives the sweep
its rule (the idle time). A phone call's chat is also deleted when the call ends. With the Agno settings, a second sweep does the same for the Agno sessions ([agno-switch](agno-switch.md)).

## Jobs

All are run by the host.

| Job | Feature | Runs |
|---|---|---|
| `hub.chat-sweep` | the program | for ever, every 10 minutes |
| `agno.chat-sweep` | the program, only with the Agno settings ([agno-switch](agno-switch.md)) | for ever, every 10 minutes |
| `calls.event-reader` | calls | for ever |
| `calls.call-log`, `calls.catch-up` | calls, only with `OPENWEBUI_CALLS_ENABLED=true` | for ever; the catch-up every `CATCH_UP_EVERY` |
| `calls.channel-keeper` | calls, only with the public address, secret and nickname | for ever, every 10 minutes |
| `desk.sweep` | desk | for ever, every `SWEEP_EVERY` minutes |
| `goto-mcp.queue-cache` | goto-mcp | for ever, every 10 minutes |

## When something fails

- A feature whose required setting is missing or blank is **off**; the others run. The log and
  `/health` name the variable.
- A feature that cannot start now (the phone's department check could not reach GoTo) is tried again
  after 1 second, then twice as long each time, up to 5 minutes. Until it starts, its routes answer 503
  on the private port and 404 on the public one.
- A job that panics, or returns when it should not, is started again after the same growing wait. A
  new copy starts only after the old one has ended, so the call log never runs twice. A job that has
  run for 10 minutes starts its waits again from 1 second.
- A panic in a request is a `500` for that request; a panic in one answer or one phone call ends only
  that one, and a phone call that panics is hung up. A panic in a phone call's ask to the backend is a
  failed ask: no more agents are asked, and the caller is put through or told sorry as when every ask
  fails (`docs/rust/phone.md`).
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
the `hub` key is removed, the chats and phone both fail, while the rest runs. Do updates outside
office hours.

Do not run two programs with `OPENWEBUI_CALLS_ENABLED=true` (a laptop and the server).

## Shared settings

A feature's setting is `OPENWEBUI_<FEATURE>_<NAME>`, where the feature is the crate's name (`CHAT`,
`PHONE`, `KB`, `CALLS`, `GOTO_MCP`, `DESK`, `SETUP`). What the whole program shares is
`OPENWEBUI_HUB_<NAME>`. A shared name (`OPENAI_API_KEY`, `CHATWOOT_*`, `GOTO_*`) is read under that name. A blank value counts
as not set.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_HUB_URL` | Open WebUI's address. The chats and phone are off without it, or when it is not a valid address; the other features still run |
| `OPENWEBUI_HUB_TOKEN` | API key of the `hub` Open WebUI account, written by `setup`. The chats and phone are off without it |
| `OPENWEBUI_HUB_PASSWORD` | Password of the same account, written by `setup`. The socket signs in with it. The chats and phone are off without it; with a wrong one they do not start, and `/health` names the variable |
| `OPENWEBUI_HUB_PUBLIC_PORT` | The public port, `8800` by default |
| `OPENWEBUI_HUB_PRIVATE_PORT` | The private port, `8801` by default |
| `OPENWEBUI_HUB_DRAIN_SECONDS` | How long a stop waits for live calls and answers, `50` by default |
| `OPENWEBUI_HUB_INBOX_FILE` | The company's inbox file, `chatwoot/inboxes.tsv` ([inboxes](inboxes.md)). The chats, the phone, the call log and desk find their Chatwoot inboxes in it by name; each is off without it |
