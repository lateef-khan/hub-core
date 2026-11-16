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

## webchat settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_WEBCHAT_MODEL` | The Open WebUI model that answers visitors (required) |
| `OPENWEBUI_WEBCHAT_WEBSITE_INBOX` | The id of the Chatwoot Web chat inbox (required); webchat answers only that inbox and ignores the events of every other inbox the agent bot is in |
| `OPENWEBUI_WEBCHAT_CHAT_IDLE_MINUTES` | A chat idle for longer than this is deleted by the sweep, `60` by default |
| `OPENWEBUI_WEBCHAT_ANSWER_WAIT_SECONDS` | How long one answer may take before the visitor gets the "something went wrong" text, `120` by default |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to read the history and teams and to change contacts (required) |
| `CHATWOOT_BOT_TOKEN` | The agent bot's token, to post answers and to hand a chat to staff (required) |

webchat also needs `OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`. Chatwoot's agent bot posts to
`POST /webchat/chatwoot` on the private port (the bot's URL is `OPENWEBUI_WEBCHAT_BOT_URL` in the secrets
file, `http://hub-agents:8801/webchat`). The Open WebUI tool posts `{ chat_id, name, args }` to
`POST /webchat/tool`. Both are for the private network only.

### The web chat hand-off

`request_human(summary, team_id, contact_fields)` hands the chat to a person. The model writes the whole private
note, from a template in its documents, and passes it as `summary` (the name stays, so a company's Open WebUI tool
keeps working). The program posts it as the private note of the conversation just as it is: no heading or other
word is added. The note carries the hidden pair `hub_core_note: transfer`, the same as a phone transfer note.
A blank note is refused before anything changes: no team, no contact field, no status change and no note, and the
model is told to write the note and call again. Otherwise the program sets the team (when one is given), saves the
contact fields that exist, opens the conversation, then posts the note, so the Desk sounds for it. A team, field or
note that Chatwoot refuses is logged and skipped; opening the conversation is the one step that must work.

## kb settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_KB_CONFIG` | Path of the YAML file that says where the cards are and how to read them (required) |
| `OPENWEBUI_KB_TOKEN` | When set, a caller must send it as a bearer token |
| `OPENWEBUI_KB_ALLOWED_HOSTS` | Host names the server answers to, with port, separated by commas, such as `hub-agents:8801`. Only loopback names are answered until it is set |
| `QDRANT_API_KEY`, `OPENAI_API_KEY` | Shared names; the keys of the card store and of the embeddings (required) |

The endpoint is `/kb/mcp` on the private port. The YAML file names the store and the embeddings
provider, each with a `kind`:

```yaml
store:                       # where the cards are stored
  kind: qdrant               # the only store built
  url: http://qdrant:6334    # Qdrant's gRPC address (port 6334), not the REST one
  collection: cards
  vector: dense
  sparse:                    # optional: a keyword search beside the dense one (see below)
    vector: bm25
    model: qdrant/bm25
provider:                    # who makes the vector of a question
  kind: openai               # the only provider built
  model: text-embedding-3-small
  dimensions: 1024
fields: { body: body }       # and the rest: see the starter kb.yaml
```

Without `sparse`, the search is the dense vector search alone. With it, `kb` also asks Qdrant for a
keyword (BM25) search of the question, with the same facet filters and no score floor, and Qdrant
merges the ranked lists with reciprocal rank fusion (`k` = 60), so a question that quotes a part
number or a code finds the card that holds it. `vector` is the name of the sparse vector on each
card and `model` is the model Qdrant uses on the question (`qdrant/bm25`). The search with `sparse`
needs Qdrant 1.16.0 or newer, the first release that documents fusion with a set `k`. The cards
must already carry that sparse vector: an existing collection cannot gain one, so the collection is
rebuilt first. Both keys are required inside `sparse`.

A `kind` that is not built is refused, and the log and `/health` say which kinds are. The `Store` trait
stays the swap point inside `kb`; a second store or provider is built when a company needs one, not
before. A company that does not use Qdrant leaves `kb` off (a blank `OPENWEBUI_KB_CONFIG`, set in
`compose.override.yaml`) and connects its own MCP search server under `servers:` in `agents.yaml`, as
any other server, or uses Open WebUI's own Knowledge.

## phone settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_PHONE_MODEL` | The Open WebUI model that answers callers (required) |
| `OPENWEBUI_PHONE_WEBHOOK_SECRET` | OpenAI's signing secret for the incoming-call webhook (`whsec_...`, required) |
| `OPENWEBUI_PHONE_FILE` | Path of the company's `voice/phone.yaml` (required) |
| `OPENWEBUI_PHONE_INSTRUCTIONS_FILE` | Path of the file that tells the voice what to be (required) |
| `OPENWEBUI_PHONE_GREETING_FILE` | Path of the file that holds what the voice says first (required) |
| `OPENWEBUI_PHONE_FALLBACK_NUMBER` | The number written to Chatwoot for a caller whose own does not come through, such as `+12015550100` (required) |
| `OPENWEBUI_PHONE_ANSWER_WAIT_SECONDS` | How long one answer may take before the caller is told it failed, `120` by default |
| `OPENWEBUI_PHONE_FALLBACK_MODELS` | Optional. The provider models, as a comma list, whose hidden copies of the phone agent are asked in this order when the agent fails (after one more try of the agent itself when it failed within 10 s; none after a timeout or a later failure), within 30 s in all. Name the same models as the agent's `fallback_models` in `agents.yaml`, which is what makes the copies. When every ask fails, the caller is put through to a person on the failure line (`transfer.failure_extension`, else the department `operator` of `departments`), or told sorry when neither is set. Blank: no copies are asked. The log and `/health` say which are set |
| `OPENAI_API_KEY` | Shared name; the key that accepts and ends calls (required) |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token: finds and makes the caller's contact and conversation and lists the teams (required) |
| `CHATWOOT_BOT_TOKEN` | Shared name; the agent bot's token: writes the call's lines and notes, sets the team and opens the conversation, so Chatwoot shows the bot as the sender (required) |
| `GOTO_CLIENT_ID`, `GOTO_CLIENT_SECRET`, `GOTO_PAT`, `GOTO_ACCOUNT_KEY` | Shared names; GoTo's keys, needed only when `transfer.mode` is `goto` (the call log reads the token as `GOTO_PERSONAL_ACCESS_TOKEN`) |

`voice/phone.yaml` names the Chatwoot inboxes, who puts a call through to staff, and which extensions the model may put a call through to:

```yaml
chatwoot:
  phone_inbox: 1   # where the calls are written
transfer:
  mode: goto       # goto: the program transfers the bridge's GoTo web call; sip-refer: OpenAI refers it
  test_target: ""  # optional; while set, every transfer goes to this extension
  extension_pattern: "[0-9]{3,5}"  # optional; the extensions the model may use (this is the default)
  failure_extension: "1107"        # optional; where a call goes when the model cannot answer
departments:       # optional; name: extension. Checked at GoTo at start; `operator` is where a failed call goes
  sales: "1101"
  operator: "1107"
call_chat_idle_minutes: 60   # optional
```

`transfer_to_staff(extension, note, team)` takes the internal extension the model read in its documents, the
whole private note, and optionally a team name. The
program puts the call through only when `transfer.extension_pattern` matches all of the extension (three
to five digits when not set), so a phone number outside the office is refused whatever the model says,
and the model is told so. The model writes the whole note, from a template in its documents, and the
program posts it as the private note of the call's conversation just as it is: no wording is added.
A blank note is refused like a wrong extension: nobody is put through, nothing is posted, and the model is
told to write the note and ask again. Web chat's `request_human` posts its note the same way (the `staff-note` crate).
When `team` is given and Chatwoot has a team of that name (the case does not matter), the program sets it on
the conversation; with no team or no such team the conversation has none, and the call goes on. The note
carries the hidden pair `hub_core_note: transfer`, which `POST /phone/handoff-note` finds it by, so the
template needs no fixed first word. When the model cannot answer, no model writes the note, and the
program writes a short `Handoff — phone` note of its own that says why and what the caller said, with
the same hidden pair. With
`test_target` set every transfer still goes there, and the pattern still applies to what the model gave.
The program does not check the office hours: the model asks the clock tool first and decides.

In mode `goto` the feature checks at start that every listed department's extension, and
`failure_extension`, exists at GoTo, and does not start, naming it, when one does not: GoTo answers a
transfer to a missing extension with success, and the caller is lost. For the same reason each
extension the model gives is checked against GoTo's extension list (read again after a minute) before
the transfer, and the model is told when GoTo has no such extension. It is tried again, as any start that fails, while
the other features run. The phone also needs
`OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`.

In mode `sip-refer` OpenAI refers the call to `sip:<extension>@<host>`: Asterisk answers 400 to a
`Refer-To` that is not a `sip:` or `sips:` URI, and its dialplan reads only the user part. The host is
the host of the incoming call's `From` address, which is the phone bridge. The log names the target URI and whether the refer was taken (`asking the voice to refer the
call`, `the voice took the refer`, `the voice refused the refer`).

### The warm-up

While the greeting plays, the phone program warms the backend up. It is always on and has no setting.
It opens the call's chat in Open WebUI (titled `call:<key>`, the chat the caller's first question
then uses) and sends the agent one message: `Warm-up: the call has started.` The caller's number, in
E.164 (`+12015550142`), goes with it as the hidden Open WebUI chat variable `caller_number`
(`chat_variables` in the completion request). Open WebUI keeps chat variables out of the model's
messages and hands them to the model's filters as `__metadata__["chat_variables"]`, in this
request and in the later ones of the chat. So the model never sees the number, and a company's
Filter can use it, for example to look the caller up and add a hint to the message.
A caller whose own number does not come through arrives as `OPENWEBUI_PHONE_FALLBACK_NUMBER`.

Hub Core does nothing with the number itself. What a call knows about its caller is the company's
Open WebUI Filter, in the company's `open-webui/filters/` folder (see `filters:` under setup).

- The warm-up never makes the caller wait. It runs on its own, outside the turn that holds the
  caller's questions to one at a time, so the first question is sent at once, even while the warm-up is
  still being answered.
- The reply goes to the voice's plan, never to its words. Only a last line that starts with `PLAN:` is
  used, as a plan from the plan tool is; every other word of the reply is dropped. A reply with no
  plan line tells the voice nothing.
- A plan that arrives after the voice has handed over the first question is dropped.
- The warm-up has 15 seconds. The greeting and the caller's first sentence take a few seconds, so a
  plan that comes much later helps nobody, and a short limit keeps the warm-up from running beside
  the first question for long. A warm-up that fails or runs out of time is logged and changes nothing
  in the call.

The phone program no longer looks up the caller's earlier handoff note in Chatwoot. A company that
wants it in the call adds it in its Filter. The note is still written to Chatwoot.

How a call ends when nobody speaks, and how the voice is helped when it does not hand a question over:

- A transfer the phone side does not take, or (GoTo API mode only) that leaves the call up for 20
  seconds, is told to the caller as "I couldn't reach the team just now". In sip-refer mode the phone side taking the transfer
  ends the hub's part: the session is hung up at once and nothing is spoken. In both modes, the end note of
  a call whose transfer went through says the call was handed to the phone system and the hub cannot see
  if anyone answered.
- When the caller spoke last and neither side has said anything for 4 seconds, or the voice's last line was
  a bare "okay", a promised look-up or a promised transfer and nothing has been said for 3 seconds, and
  the caller's words were never handed over, the program sends the caller's last turn to the model
  itself (not words the voice already answered).
- A line nobody speaks on is asked "Are you still there?" after 30 seconds. After 30 more it hears a short
  goodbye and is hung up. A call whose voice said goodbye and then went quiet for 6 seconds is hung up
  too, and its end note says "the AI ended the call": the voice often says goodbye without handing it
  to the model, so no `end_call` comes.
- The model may end its reply with one line `PLAN: ...`. Only the reply's last non-empty line counts, and only
  when it starts with the plain capital label `PLAN:` (not `Plan:`, not inside markdown); a `Plan:` line
  anywhere else is spoken. The program cuts that one line off before the voice reads the reply and gives it to the voice as the plan (a thinking note, spoken after the answer). The `plan` tool of
  the Python tool `phone_call` is gone; a plan from an older copy of it still works.
- The voice gets a thinking note the moment it hands a question over, and one for each tool the model
  starts.
- Each call is one `phone.call` span (call key, `end_reason`, `duration_ms`) and each question to the
  model a `phone.turn` span under it (`wait_ms`, `tools`, `rounds`, `outcome` of `answered`, `timed_out`,
  `failed` or `caller_left`). The request to Open WebUI carries the turn's `traceparent`, so Open WebUI's
  trace of the answer (model calls, tool calls) is a child of the turn in Tempo. Debug logs name the type
  of every event of the voice session, never what it holds.

`test-caller` is a dev tool, not part of the image: a scripted caller that opens a direct
GPT-Live session and plays recorded lines (`tests/audio/*.pcm`, PCM16 at 24 kHz) into the same
call code. The lines in `tests/audio` are `price` ("how much was that again"), `person` ("can I talk to a person") and `bye` ("no, that's all, thanks, bye"). The first line, `console`, which names a machine, is not kept in the repository: it is recorded at the release test pass with a placeholder model ("x80") and put in `OPENWEBUI_TEST_CALLER_AUDIO_DIR`. It uses the feature's settings and `OPENWEBUI_HUB_URL`, `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD`, plus `OPENWEBUI_TEST_CALLER_SCRIPTS` (such as
`console,price,person;console,bye`, one call per script), `OPENWEBUI_TEST_CALLER_AUDIO_DIR`,
`OPENWEBUI_TEST_CALLER_CALLS` and `OPENWEBUI_TEST_CALLER_TOOL_PORT` (`8790`; Open WebUI's phone tool must point at it). It talks to the real model and to OpenAI.

Only the webhook (`POST /phone/webhook` on the public port) faces the internet; it refuses a
request whose signature is wrong. The tools (`POST /phone/tool` on the private port, body
`{ chat_id, name, args }`) are for the private network only.

### The handoff note door

A company's Open WebUI Filter that wants the caller's earlier handoff note in the call asks the
program for it with `POST /phone/handoff-note` on the private port (`http://hub-agents:8801/phone/handoff-note`
from Open WebUI), body `{ "caller_number": "+12015550142" }`. The Filter does not hold a Chatwoot
token: Open WebUI lets any of its administrators run Python and read what the container holds, and
this program already holds the token.

- `200` with `{ "note": "<text>" }`: the newest private note on the caller's conversation in the phone
  inbox (`chatwoot.phone_inbox` in `voice/phone.yaml`) that carries the hidden pair
  `hub_core_note: transfer`. The program puts that pair on every private note a transfer leaves
  (Chatwoot's `content_attributes`, which staff do not see), so the note is found by the pair and
  not by words the model wrote. The text is as Chatwoot holds it; the Filter decides what to keep and
  what to tell the model. Only the newest page of messages is read. Notes left before this pair
  existed are not found.
- `200` with `{ "note": null }`: the caller is not a contact, the contact has no conversation in the
  phone inbox, or the conversation has no handoff note.
- `502` when Chatwoot answers with an error, `504` when it takes more than 3 seconds. The Filter treats
  both as no note.

The door only reads Chatwoot, and the route has no password, like every route on the private port.
The door is on while the phone feature is on.

## clock tool

`clock` has no settings and is always on. `POST /clock/open_now` on the private port answers whether a
team is open now, from the real clock, so no model works out a day or a time itself. Hub Core's Python
tool `clock.py` (`open_now`) posts to it; an agent lists it under `python_tools`. The schedule comes from
the agent's own documents, and the program knows no company's hours.

```json
{
  "time_zone": "America/Chicago",
  "week": { "mon": "09:00-17:00", "tue": "09:00-17:00", "wed": "09:00-17:00", "thu": "09:00-17:00", "fri": "09:00-17:00" },
  "closed": [{ "date": "2026-11-26", "name": "Thanksgiving" }, "2026-12-25"],
  "special": [{ "date": "2026-12-31", "hours": "09:00-12:00", "name": "New Year's Eve" }]
}
```

- `time_zone` is an IANA name; daylight time follows by itself (`chrono-tz`).
- `week` has the keys `mon` to `sun`, each `HH:MM-HH:MM` in 24 hours. A weekday that is not there is closed.
- `closed` days are closed all day. An entry is `{ date, name }` or the bare date; `name` is optional.
  `closed` is required, so forgotten holidays are an error; `[]` says there are none.
- `special` days have their own hours in place of the weekday's; `name` is optional.
- `now` (an RFC 3339 time) is optional and is for tests; without it the answer is for the real time.

The answer is 200:

```json
{ "open": false, "time_zone": "America/Chicago", "now": "Thursday 10:00",
  "today": "closed (Thanksgiving)", "next_opening": "Monday 2026-11-30 09:00" }
```

`today` is the hours, or `closed`, each with the holiday's or special day's name in brackets when it has
one. `next_opening` skips the holidays and is none when the schedule is never open. `opens_in_minutes`
is there only when it opens later today. An input that cannot be used (an unknown time zone, hours that
close before they open, an unknown weekday key, no `closed`, a date in `closed` and in `special`) is a 422 with
`{ "error": "..." }` that says what to fix.

## calls settings

| Setting | Meaning |
|---|---|
| `OPENWEBUI_CALLS_PHONE_INBOX_ID` | The Chatwoot inbox that holds the phone calls (required) |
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

## Upgrading from the five programs

A company's own files are not rewritten by an upgrade, so change these things by hand (the starter
files show the new values), then run `just open-webui setup`:

1. `agents.yaml`: `service_accounts: [hub]` in place of `[glue, sideband]`. Setup writes
   `OPENWEBUI_HUB_TOKEN` and `OPENWEBUI_HUB_PASSWORD` (the program needs both), removes the two old accounts, and the old `OPENWEBUI_GLUE_TOKEN` and
   `OPENWEBUI_SIDEBAND_TOKEN` keys can be deleted from `secrets/<env>.env`.
2. `agents.yaml`: `servers.kb.url` is `http://hub-agents:8801/kb/mcp` (the old `http://kb:8791/mcp` has no host).
3. `agents.yaml`: list the `Service accounts` group in the `groups` of the guest and phone agents, else the
   `hub` account gets "Model not found". Also set the `url` valve of the two Python tools in Open WebUI to
   `http://hub-agents:8801/webchat/tool` and `http://hub-agents:8801/phone/tool`.
4. `secrets/<env>.env`: `OPENWEBUI_WEBCHAT_BOT_URL=http://hub-agents:8801/webchat`, then `just chatwoot setup`, so the
   agent bot posts to the new host.
5. The tunnel and the callers: the Cloudflare rows go to `http://hub-agents:8800` (the whole hub host, and
   `/desk/*` on Chatwoot's host), the voice provider's webhook address ends in `/phone/webhook`, and
   `OPENWEBUI_CALLS_PUBLIC_URL` is `https://<hub host>/calls` (the old address without `/calls` has no route
   and calls stays off, naming the variable).
6. `open-webui/kb.yaml`: the `qdrant:` key becomes `store:` with `kind: qdrant` added, and the `embeddings:`
   key becomes `provider:` with `kind: openai` added (below). A kind that is not built is refused.
7. An agent with `terminal: true` lists `skills: [excel-and-charts]`: the skill moved out of the terminal
   image into Open WebUI's skills (below).
8. An agent that ran on another model than the others, or at a lower reasoning effort, in the old setup (set
   by hand in Open WebUI's admin screens): give it `base_model:` and `effort:` in `agents.yaml`
   (above), so the choice is kept in git and applied at every setup. A choice made by hand is not read: setup
   puts back the model the file names, and takes away an effort the file does not name.
9. Run `just open-webui setup` again after upgrading to a version that has `effort:` (v0.15.0 wrote it as
   `reasoning_effort` on every connection). On a connection whose API type is Responses the provider
   refused that param and the agent failed with "Unsupported parameter: 'reasoning_effort'". Setup now
   writes the form the connection takes (below) and removes the old param from a model that had it. No change to `agents.yaml` is needed.

Every name that changed, so nothing is missed in the company's files (`secrets/<env>.env`,
`compose.override.yaml`, `agents.yaml`, `kb.yaml`, the tunnel and the callers' addresses):

| Was | Is |
|---|---|
| the feature `glue` | `webchat`: `/health` names it `webchat` |
| the feature `sideband` | `phone`: `/health` names it `phone` |
| `OPENWEBUI_GLUE_<NAME>` | `OPENWEBUI_WEBCHAT_<NAME>` (`MODEL`, `WEBSITE_INBOX`, `CHAT_IDLE_MINUTES`, `ANSWER_WAIT_SECONDS`, `BOT_URL`) |
| `OPENWEBUI_SIDEBAND_<NAME>` | `OPENWEBUI_PHONE_<NAME>` (`MODEL`, `WEBHOOK_SECRET`, `INSTRUCTIONS_FILE`, `GREETING_FILE`, `FALLBACK_NUMBER`, `ANSWER_WAIT_SECONDS`) |
| `OPENWEBUI_SIDEBAND_PHONE_FILE` | `OPENWEBUI_PHONE_FILE` |
| the compose variables `GLUE_<NAME>` | `WEBCHAT_<NAME>` (`MODEL`, `CHAT_IDLE_MINUTES`, `ANSWER_WAIT_SECONDS`) |
| the compose variables `SIDEBAND_<NAME>` | `PHONE_<NAME>` (`MODEL`, `ANSWER_WAIT_SECONDS`) |
| `POST /glue/chatwoot`, `POST /glue/tool` | `POST /webchat/chatwoot`, `POST /webchat/tool` |
| `POST /sideband/webhook`, `POST /sideband/tool` | `POST /phone/webhook`, `POST /phone/tool` |
| the Python tool valves `http://hub-agents:8801/glue/tool`, `.../sideband/tool` | `.../webchat/tool`, `.../phone/tool` |
| `kb.yaml` `qdrant: { url, collection, vector }` | `store: { kind: qdrant, url, collection, vector }` |
| `kb.yaml` `embeddings: { model, dimensions }` | `provider: { kind: openai, model, dimensions }` |
| the skill `excel-and-charts` in the terminal image | a skill of Open WebUI, shipped in `hub/open-webui/skills/`; the agent lists it |
| the old ERPNext URL key in `secrets/<env>.env` | `ERPNEXT_HUB_URL`: the Hub's public origin, `https://chat.<domain>`. `just erpnext front-door-setup` reads only the new key, so rename it before you run that recipe again |

## desk settings

`desk` signs staff in to Chatwoot with ERPNext. Chatwoot sends a signed-out person to
`GET /desk/open` (set `HUB_LOGIN_URL` to it); ERPNext sends them back to `GET /desk/callback`;
they land in Chatwoot with a one-time sign-in link. Both routes are on the public port.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_DESK_ERP_URL` | ERPNext's address (required) |
| `OPENWEBUI_DESK_ERP_PUBLIC_URL` | The address a browser reaches ERPNext at, when `OPENWEBUI_DESK_ERP_URL` is one only the containers can reach; the sign-in page the browser is sent to uses it. Blank means the same address |
| `OPENWEBUI_DESK_CLIENT_ID`, `OPENWEBUI_DESK_CLIENT_SECRET` | The ERPNext OAuth client staff sign in with: grant `Authorization Code`, scopes `all openid`, redirect `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ROLE` | The ERPNext role that gives access to Chatwoot, or several role names separated by commas; a user who holds any one of them may sign in, and the sweep checks the same list. Spaces around a name and empty items are ignored. A blank value, or one of only commas and spaces, turns `desk` off (required) |
| `OPENWEBUI_DESK_PUBLIC_URL` | Where staff reach this program from outside, such as `https://desk.example.com`; the redirect URI is `<public url>/desk/callback` (required) |
| `OPENWEBUI_DESK_ERP_API_KEY`, `OPENWEBUI_DESK_ERP_API_SECRET` | An ERPNext API user that may read `User`; the sweep uses it (required). A key or secret that cannot go in an HTTP header turns `desk` off, and the log names both settings |
| `OPENWEBUI_DESK_PHONE_INBOX`, `OPENWEBUI_DESK_WEBSITE_INBOX` | Chatwoot inboxes new staff are put in; one left blank is skipped |
| `OPENWEBUI_DESK_SWEEP_EVERY` | Minutes between two sweeps, `5` by default; the first runs at start |
| `CHATWOOT_URL`, `CHATWOOT_ACCOUNT_ID` | Shared names; where Chatwoot is (required) |
| `CHATWOOT_ADMIN_TOKEN` | Shared name; an administrator's token, to list the members and to put users in inboxes (required) |
| `CHATWOOT_PLATFORM_TOKEN` | Shared name; the Platform App's token, to make users, put them in the account and make sign-in links (required) |

A person who signs in is linked to the Chatwoot user with their email (made if there is none). The
link is two custom attributes on that user, `hub_erp_user` and `hub_desk_ready`; there is no
database. The sweep takes a linked user out of the account when their ERPNext user is
off, missing, or no longer holds the role. Members the program did not link are left alone.

## setup settings

`hub-agents setup` runs once, on demand, and is safe to run again: it finds every item by name and
writes only what differs. An item that fails is logged and skipped; the exit status is then 1.
Standard output holds only `OPENWEBUI_<ACCOUNT>_TOKEN=<key>` and `OPENWEBUI_<ACCOUNT>_PASSWORD=<password>`
lines, two for each service account (`OPENWEBUI_HUB_TOKEN`, `OPENWEBUI_HUB_PASSWORD`); everything else is
on standard error. A run sets an account's password only when the environment holds none for it
(`OPENWEBUI_<ACCOUNT>_PASSWORD`); with one, it signs in with it and leaves the password alone, because a
new password would end the sign-in of the running program. A stored password the account does not take
is an error that says to empty it and run again. The service accounts go in a
`Service accounts` group, the only group setup lets make API keys. An account at `@service.local`
that `agents.yaml` no longer lists is removed, so the two accounts the `hub` account replaced go at
the next run; no other address is touched.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_SETUP_URL` | Open WebUI's address (required) |
| `OPENWEBUI_SETUP_TOKEN` | An administrator's API key (required) |
| `OPENWEBUI_SETUP_AGENTS` | Path of the company's `agents.yaml` (required); prompt files are named relative to its folder |
| `OPENWEBUI_SETUP_HUB_DIR` | Hub Core's Open WebUI folder (required); `tools/*.py` are Python tools, `filters/*.py` are filters that apply to every model, and `skills/` holds skills and docs (see "Skills and pinned parts") |
| `OPENWEBUI_SETUP_COMPANY_TOOLS` | The company's own Python tools, `*.py`; blank means none |
| `OPENWEBUI_SETUP_COMPANY_FILTERS` | The company's own Python filters, `*.py`; blank means none. A filter runs only for the agents that name it under `filters:` |
| `OPENWEBUI_SETUP_LOGO` | The brand logo, a PNG, JPEG, GIF or WebP file; it becomes the picture of every agent model and is updated when the file changes. An SVG, or any other type, stops the program (Open WebUI refuses SVG pictures and turns an invalid one into no picture). Blank leaves Open WebUI's default picture |
| `OPENWEBUI_SETUP_TERMINAL_KEY` | The key Open WebUI signs in to the Hub terminal with (compose passes `OPENWEBUI_TERMINAL_API_KEY`, and only while `OPENWEBUI_TERMINAL_ENABLED` is `true`). Blank while an agent has `terminal: true` is a failed item that names `OPENWEBUI_TERMINAL_API_KEY` and says the terminal must be on; with no such agent it is not read |
| `OPENWEBUI_SETUP_TERMINAL_URL` | The Hub terminal's address as Open WebUI reaches it; blank means `http://open-terminal:8000`, the compose service |

A header of a server in `agents.yaml` names the environment variable that holds its value; a missing
one stops the program.

```yaml
base_model: <provider model id>     # hidden record, granted to every group; the agents' model unless one names its own
task_model: <model id>              # optional: runs Open WebUI's titles, tags and follow-ups
servers:
  <id>: { url: <mcp url>, headers: { <Header>: <ENV_NAME> } }
service_accounts: [hub]
agents:
  <agent>:
    model: <id>
    name: <shown name>
    base_model: <provider model id> # optional: this agent's own model; default is the top-level base_model
    effort: low                     # optional: low, medium or high; default is Open WebUI's own
    fallback_models: [<provider model id>]   # optional: hidden copies of this agent on these models, in order (see below)
    prompt: <file>
    groups: [<role>]                # one Open WebUI group per role, named like it
    tools: { <server>: [<tool>] }   # one connection <server>-<agent>, filtered to these tools
    python_tools: [<id>]
    filters: [<id>]                 # company Python filters that run for this agent only (see below)
    skills: [<name>]                # loaded on demand: a skill or doc whose id is <name>
    pinned: [<name>]                # always in the prompt: a skill or doc whose id is <name>
    compact_token_threshold: 60000  # optional: summarize a chat longer than this many tokens
    terminal: true                  # optional: the Hub terminal (see below); default false
```

The agents the Hub's program asks (guest, phone) list `Service accounts` in `groups`. Open WebUI
answers "Model not found" to a user who has no read grant on the model and on every model it is built
on, and that group is the one the `hub` account is in. Setup also grants the group the base model and
the Python tools those agents name.

### Company filters

A company's Open WebUI Filter (a Python `class Filter`) is the company's own code and lives in the
company's repository, in the folder `OPENWEBUI_SETUP_COMPANY_FILTERS` names (`open-webui/filters/`,
next to `open-webui/tools/`). Setup installs each file there as a filter that is on but not global,
and `filters: [<id>]` on an agent, where the id is the file name without `.py`, sets the filters of
that agent's model (`meta.filterIds`) and no other. The key is how setup owns the list: an agent
without it has none, and takes away one that an earlier run set. A name with no file in the folder
is a failed item for that agent, which is then not updated; the exit status is 1. Hub Core's own
filters in `hub_dir/filters/` stay global, are not named in `agents.yaml`, and an id is not used
by a Hub Core filter and a company one both.

The phone agent's Filter gets the warm-up message and its `caller_number` chat variable (see the
warm-up under the phone settings).

### A model and a reasoning effort for one agent

Every agent is built on the top-level `base_model`, unless it names its own `base_model:`. A company
can run its administrators' agent on a stronger model and leave the others on the cheaper one. Setup
makes the record of every model an agent is built on hidden and readable by every group, the way it
does for the top-level one, and builds each agent's model on its own.

`effort:` is `low`, `medium` or `high`; any other word stops the program with a message that names
the three. It is how much the model reasons before it answers: a phone agent on `low` answers faster.
A provider takes the effort in one form for each API, so setup writes the form of the AI connection
the agent's base model is served by (admin settings, AI connections, the connection's API type):

| The connection's API type | What setup writes in the model's params | What the provider gets |
|---|---|---|
| Chat completions | `reasoning_effort: low` | `"reasoning_effort": "low"` |
| Responses | `custom_params: {reasoning: {effort: low}}` | `"reasoning": {"effort": "low"}` |

The form follows the connection, not the model's name, so two agents on two connections each get
their own. A Responses connection refuses `reasoning_effort` (OpenAI: "In the Responses API, this
parameter has moved to 'reasoning.effort'"), and Open WebUI v0.13.0 puts a model's `custom_params`
into the request as they are (`utils/payload.py`, `apply_model_params_to_body_openai`). Setup reads the
connections and the model list from Open WebUI. If it cannot tell which connection a base model uses,
the agent's effort is left as saved and the item is reported as failed.

Without `effort:` the agent's model carries neither form, so the provider's own default applies, and
an effort that setup set earlier is taken away at the next run. The same run takes away the form
of the other API type, so a model that an older setup gave `reasoning_effort` on a Responses connection
is fixed by running setup again.
Setup owns these two places (`reasoning_effort` and `custom_params.reasoning.effort`); every other
param a person set by hand in Open WebUI stays, and so does the rest of `custom_params`. Both keys are
kept in `agents.yaml`, so a new Open WebUI server gets them at its first `just open-webui setup`.

### Fallback models for one agent

Open WebUI v0.13.0 cannot run an agent on another base model for one request, and it does not retry a
failed provider call. `fallback_models:` is the way around it: setup makes one hidden copy of the agent
for each listed model. The copy has the same prompt, tools, filters, skills, pinned parts, groups,
terminal and chat length, and the effort in the form of that model's connection; only the base model
differs. Its id is `<agent model id>-fallback-<model id>` (the model id in lower case, with any character
Open WebUI does not take in an id turned into `-`), for example `phone-fallback-gpt-6-sol`; its name is
`<name> (fallback <model id>)`. The copies use the agent's own tool connections, and each fallback model
is hidden and readable by every group like any other base model.

A copy whose model leaves the list is removed at the next run; setup finds the copies by the prefix
`<agent model id>-fallback-`. A model that is blank, the agent's own base model, or gives the same copy
id as another entry (`OpenAI/GPT-5` and `openai:gpt-5`, say) stops the program with a message. The phone reads the same list from `OPENWEBUI_PHONE_FALLBACK_MODELS` (comma
separated, blank means none) and asks the copies in that order after its own model fails.

### Open WebUI's built-in tools

Open WebUI v0.13.0 gives every model its own tools unless the model's `meta.builtinTools` switches
them off (a switch it does not find is on). One of them, `ask_user`, asks the person in the browser a
multiple-choice question and waits up to 120 seconds for a click. A phone call and a chat the program
asks have no browser, so a turn that reached it stalled until the wait ran out.

An agent that sets `builtin_tools` in `agents.yaml` keeps on only the tools it lists, and setup
switches every other one off. An agent without the key keeps Open WebUI's defaults, untouched. Set the
key on an agent nobody sits at a screen for (the phone and guest agents):

```yaml
agents:
  phone:
    builtin_tools: []                   # none: `user_input` and the rest are off
  staff:
    builtin_tools: [time, web_search]   # only these two are on
```

The names are `automations`, `calendar`, `channels`, `chats`, `code_interpreter`, `image_generation`,
`knowledge`, `memory`, `notes`, `notifications`, `subagents`, `tasks`, `time`, `tools` (Tool
Creation), `user_input` and `web_search`; any other name makes `agents.yaml` refuse. The skills tool follows `skills` (above). The
tools that read uploaded files are left as they are, because setup turns uploads on for every agent. A
switch of an agent that sets the key and was changed by hand in Open WebUI is put back at the next run;
an agent without the key is never changed.

### Skills and pinned parts

Skills are kept in Open WebUI, in one scheme. A company keeps them under `open-webui/skills/` beside
`agents.yaml` (or under `open-webui/docs/`, which is read instead when that folder exists); Hub Core ships its own the same way, in `hub/open-webui/skills/` (the image's
`/opt/hub/open-webui/skills/`). The names are lower-case letters, digits, `-` and `_`. The skill's id in
Open WebUI comes from where it is, with the folder names joined by `-`:

| What is in the folder | Id |
|---|---|
| `skills/vat-rules/SKILL.md` (a skill folder: its supporting files go with it) | `vat-rules` |
| `skills/company/hours.md` (a doc in a tree folder) | `company-hours` |
| `skills/service/index.md` (a folder's own doc is its `index.md`) | `service` |
| `skills/tax/vat/SKILL.md` (a skill folder inside a tree folder) | `tax-vat` |

A folder with a `SKILL.md` is a skill folder: everything under it belongs to that skill, and a doc
inside it is not read as another. Any other folder is a tree folder: setup reads its `.md` files and
goes into its folders, and ignores other files. A `.md` file whose id is not a valid name (such as
`README.md`) is for people and is ignored. Two docs with the same id, wherever they are (a doc and a skill
folder, or Hub Core's and the company's), are an error that names both paths. Each doc starts with a head
between two `---` lines that holds `name:` (the id when it has none) and `description:`, then the
instructions; other keys are left to the model. Setup uploads a doc to Open WebUI as that skill's
`SKILL.md`.

```markdown
---
name: Returns policy
description: How returns and refunds are handled. Load it for any question about sending a part back.
---
```

An agent names skills in two ways. They are not the same thing, and a name cannot be both for one agent
(`agents.yaml` is refused):

| Key | What it does |
|---|---|
| `skills: [..]` | **Loaded on demand.** Setup makes each listed skill in Open WebUI and lets the groups of the agents that list it read it. Open WebUI's skills tool lists, to the model, every skill the person may read (its name and description) and loads one when the task calls for it. Which skills a person sees is decided by group access, not by the model |
| `pinned: [..]` | **Always loaded.** Setup writes the model's system prompt as the agent's prompt file, then the text of each pinned part (what `SKILL.md` says after its head), in the order listed, each after a blank line. The text is there from the first turn, and no prompt repeats it. A part that no agent lists under `skills` is not made in Open WebUI |

How setup applies them, every run (safe to run again; it writes only what differs):

- Each listed skill is made or updated with `SKILL.md` and its supporting files, and read access for the
  groups of the agents that list it. The `description` is required: the model reads it to decide whether to
  load the skill.
- Open WebUI's skills tool is **on** for the model of an agent that lists skills and **off** for one that
  lists none. Group access decides who may load what, not the model: a person who is in the groups of
  two agents sees the skills of both in either agent's chats.
- Setup labels each skill it makes `hub-setup`. A skill with that label that no agent lists any more is
  deleted. A skill without it (a person made it in Open WebUI) is never changed or deleted, and a listed
  name that is already taken by such a skill is a failed item that says so.
- A listed skill with no skill folder or doc, a skill with no description and a pinned part with none are failed
  items; the rest goes on. A pinned part with none leaves the agent's model as it was.
- Open WebUI also offers the skills tool's `create_skill` and `update_skill_files` to the people who
  may write skills (administrators); a skill setup made is put back as the files say at the next run.

What this relies on, read in Open WebUI v0.13.0 and run against it: the skills API (`/api/v1/skills`:
create with `files`, `meta.tags` and `access_grants`; an update needs `expected_version_id`, which
setup takes from the skill it just read, and leaves the readers alone, so setup sets changed readers
with `/api/v1/skills/id/<id>/access/update`; the export gives the files, which is how an unchanged skill is
told from a changed one; names are unique, ids are `[a-z0-9_-]+`), `meta.builtinTools.skills` of a model
(a switch Open WebUI does not find is on), and the middleware that adds an `<available_skills>` list of
the skills the person may read when the model's skills tool is on, and none when it is off.

### The Hub terminal

An agent with `terminal: true` opens the Hub terminal in its chats: Open Terminal in one container
(`terminal-image/README.md`), where the agent runs Python to make Excel files and charts. Setup makes
one connection in Open WebUI's terminal settings, `hub-terminal`, and sets `meta.terminalId` of each
such agent's model to it. The connection is readable by the groups of the agents that have the
terminal and by no one else, so a person outside those groups does not see the terminal in the chat or
reach it through Open WebUI, and the rules for using it live in the terminal (its `AGENTS.md`), not in
the agents' prompts. The recipes for Excel files and charts are Hub Core's skill `excel-and-charts`: the agent
with `terminal: true` lists it under `skills`. With no agent that has `terminal: true`, setup removes the
connection and the agents' terminal; another terminal connection, or a terminal a person chose for a
model by hand, is kept. Start the terminal before setup (`just open-webui up`): Open WebUI reads the
terminal's API description when it saves the connection.

### What setup sets in Open WebUI for every company

Open WebUI v0.13.0 reads each of these from its database after its first start, so an environment
variable only seeds an empty database. Setup reads each one, and writes it only when it differs, so a
company that changed one by hand has it set back at the next run.

| What | Value | Where |
|---|---|---|
| Tool calling of every agent model | native | the model's `params.function_calling` |
| Skills tool of every agent model | on for an agent that lists `skills`, off for one that lists none | the model's `meta.builtinTools.skills` |
| Other built-in tools of an agent model that sets `builtin_tools` | on only for the ones it lists, off for the rest; `user_input` (Open WebUI's `ask_user`, which waits up to 120 s for a click in a browser) is off unless listed. An agent without the key is left as it is | the model's `meta.builtinTools.<tool>` |
| Files in the prompt, citations, uploads | off, off, on | the agent models' `capabilities`: files are read whole by Open WebUI's grep tools, which it offers while uploads are on and files in the prompt are off |
| Memories in the system prompt | off | admin settings, `ENABLE_MEMORY_SYSTEM_CONTEXT` |
| Splitter, chunk size, overlap, top K | `token`, 2000, 200, 15 | retrieval settings |
| Embedding and the vector database for files | bypassed: files are stored as text | retrieval settings, `BYPASS_EMBEDDING_AND_RETRIEVAL` |
| Context compaction | on (Open WebUI summarizes a chat that passes 80000 tokens; an agent can lower this with `compact_token_threshold`) | chat settings |
| Autocomplete, tags generation, retrieval query generation, follow-up generation | off, off, off, off (each costs model calls) | task settings, `ENABLE_AUTOCOMPLETE_GENERATION`, `ENABLE_TAGS_GENERATION`, `ENABLE_RETRIEVAL_QUERY_GENERATION`, `ENABLE_FOLLOW_UP_GENERATION` |
| Task model | the `task_model` of `agents.yaml`, when it names one | task settings |

Setup never sets these, because they belong to the company: the embedding engine and model
(`RAG_EMBEDDING_ENGINE`, `RAG_EMBEDDING_MODEL`, or Admin Panel > Settings > Documents), the agent
models, web search, the PGVector database, and the document readers (Tika, Docling). The Hub terminal
is off until a company turns it on (`terminal-image/README.md`).

## Telemetry settings

The program starts its logs, traces and metrics through `hub_settings::telemetry::Telemetry`. Logs
go to the console. Traces and metrics go over OTLP/HTTP and are off unless the endpoint is set. These
are the OpenTelemetry names, shared with Open WebUI:

| Setting | Meaning |
|---|---|
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Where to send traces and metrics, such as Grafana Cloud's OTLP gateway (`https://otlp-gateway-<zone>.grafana.net/otlp`). Blank or missing turns them off |
| `OTEL_BASIC_AUTH_USERNAME`, `OTEL_BASIC_AUTH_PASSWORD` | The sign-in, sent as an `Authorization: Basic` header; for Grafana Cloud the instance id and an access token. Open WebUI reads the same two names. The password is a secret; never logged |
| `OTEL_EXPORTER_OTLP_HEADERS` | Instead of the pair, a ready header such as `Authorization=Basic%20<base64>`; it wins over the pair |
| `OTEL_SERVICE_NAME` | The service name in the traces; `hub-agents` by default (`setup` uses `setup`). A feature's routes and start run in a `feature` span (its `name`) and each job in a `job` span (its `feature` and `name`), so a log line, a trace and a panic say which part wrote them |

Every value is read as the text it was written as: Grafana Cloud's instance id is all digits and is a user
name, not a number. Open WebUI sends only agent data: the compose template turns its metrics off
(`ENABLE_OTEL_METRICS`) and leaves the health check, the socket, the static files and the profile
pictures out of its traces (`OTEL_PYTHON_FASTAPI_EXCLUDED_URLS`).

Each port's HTTP server also records every request as a span and as the metrics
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

The rules every crate follows are in [CLAUDE.md](../CLAUDE.md). For Rust work, agents also use the
`rust-skills` skill in [.claude/skills/rust-skills/](../.claude/skills/rust-skills/SKILL.md).
