# phone settings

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

The calls are written in the inbox that the company's inbox file says `phone` for (`OPENWEBUI_HUB_INBOX_FILE`,
[inboxes](inboxes.md)), found in Chatwoot by its name; without one the phone is off. `voice/phone.yaml` names who
puts a call through to staff, and which extensions the model may put a call through to:

```yaml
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
told to write the note and ask again. The chats' `request_human` posts its note the same way (the `staff-note` crate).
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
  inbox (the `phone` inbox of the inbox file) that carries the hidden pair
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
