# The `agno` crate

`rust/crates/agno`: the Rust programs' client for the Hub's AgentOS, the Agno server of
[agno-image/README.md](../../agno-image/README.md). It runs an agent or a workflow by its entry name in a session, and
signs each call with the program's own key. It follows the [SDK crate rules](sdk-crates.md).

The chat and the phone use it when an inbox or the phone line names an Agno agent; every switch stays on Open WebUI
by default ([agno-switch](agno-switch.md)).

```rust
let key = RunKey::from_pem(&secret_pem)?;
let client = AgnoClient::new(agno_url, key).with_trace_context(current_traceparent);
let session = Session::start("chatwoot:12");
let answer = client
    .agents()
    .run("helper", &session, question, RunOptions::default(), Some(progress), wait)
    .await?;
client.sessions().delete(&session).await?;
```

## What it does

| Call | Agno route | What it gives |
| --- | --- | --- |
| `agents().run(agent, session, message, options, progress, wait)` | `POST /agents/<agent>/runs` | The answer's text and Agno's run id |
| `workflows().run(workflow, ...)` | `POST /workflows/<workflow>/runs` | The workflow's answer, its last step's content |
| `agents().cancel(agent, session, run_id)`, `workflows().cancel(...)` | `POST /<agents or workflows>/<id>/runs/<run>/cancel?session_id=` | Nothing |
| `sessions().delete(session)` | `DELETE /sessions/<session>` | Nothing |
| `sessions().sweep(prefix, idle, page)` | `GET /sessions?sort_by=updated_at&sort_order=asc`, at most 10 pages from `page`, and a delete for each stale session of the prefix | How many went, and the page the next pass starts at |

- **A session** is a `Session { id, user }`. `Session::start(user)` makes a new id and costs no call: Agno makes the
  session on its first run. A run with the same `Session` continues the conversation. Agno keeps `user` as the
  session's user and refuses a run in another user's session.
- **A run** sends the form fields Agno's own client sends: `message`, `stream=true`, `session_id`, `user_id`, and
  `metadata` (JSON) when `RunOptions.metadata` is set. Metadata is hidden from the model; Agno hands it to the
  agent's hooks and tools.
- **The stream.** The client reads Agno's server-sent events. `progress` gets a `ToolStarted` the first time each
  tool call begins (`ToolCallStarted`), as the phone needs. The run's own `RunCompleted` (or `WorkflowCompleted`) is
  the answer; a step's or a nested run's end is not. A structured answer comes back as its JSON.
- **A workflow step that failed** fails the run, also inside a Condition, a Router, a Loop or a Parallel. Agno's
  default runs a failed step again, skips it and ends well, as [the ERP's Agno client](../agno/erp-client.md) found.
- **The wait.** When `wait` runs out, or the run waits for a person's yes (`RunPaused`), the client cancels the run
  and fails. When the caller drops the run's future first (a timeout of its own, a hang-up), the client cancels
  the run in the background.
- **Telemetry.** `with_trace_context` sends the caller's W3C `traceparent` with each run, as the
  `open-webui` crate does, so Agno's trace of the run joins the caller's.
- Nothing is tried again, so a run never starts twice. A call that is not a run has 30 seconds; a run's stream may
  stay quiet for 120 seconds.

## The program's own key

Each call signs a new run note: a JWT, Ed25519 (`EdDSA`), with the claim names of
[the ERP's run note](../erp-app/ai-agent-rights/run-note.md). The key is the program's, not the ERP's.

| Claim | Value |
| --- | --- |
| `sub` | The session's user. Agno makes it the run's user. A sweep: the prefix |
| `act.sub` | The agent or workflow the call runs or cancels. A session delete has none |
| `kind` | `program`: a run a Hub program starts for a visitor or a caller, with the agent's own rights |
| `aud` | `hub-agno` |
| `scopes` | A run or a cancel: `agents:<agent>:run` or `workflows:<workflow>:run`, that one only. A delete: `sessions:delete`. A sweep: `sessions:read` and `sessions:delete` |
| `exp` | A run: its wait and 60 seconds. A cancel, a delete or a sweep: 60 seconds |

- `RunKey::from_pem` takes the private key as PKCS#8 PEM text, as `openssl genpkey -algorithm ed25519` writes it.
  It signs a note once at once, so a bad key fails at start. The program reads the text from its settings; the
  crate reads no setting.
- The key and the notes are never logged. `RunKey`'s `Debug` shows nothing of it, and the `Authorization` header
  is marked sensitive.
- Agno holds the program's public key beside the ERP's (`PROGRAM_JWT_VERIFICATION_KEY`), and the ERP takes a
  `program` note on the agent's tool calls, checked with the same key ([agno-switch](agno-switch.md)).

## Errors

One `Error`. Its text never holds the key, a note or the message.

| What happened | Variant |
| --- | --- |
| Agno answered 4xx or 5xx: a note it does not take (401), a missing scope (403), an unknown id (404) | `Api { status, body }` |
| Agno could not be reached | `Http` |
| The run failed, a step failed, or the stream sent its `error` frame | `RunFailed(reason)` |
| The run was cancelled | `Cancelled(reason)` |
| It waits for a person's yes (cancelled) | `Paused` |
| No answer within the wait (cancelled) | `Timeout` |
| The stream ended or broke before the run did | `StreamEnded`, `Stream` |
| An empty answer | `EmptyAnswer` |
| The key cannot sign | `InvalidKey` |

## Tests

`cargo test -p agno`. The unit tests in `src/runs/utils/event.rs` read events in the shapes Agno 3.3.0 sends. The
tests in `tests/` run the client against wiremock with event streams in Agno's SSE format, and check each note's
signature with the public half of RFC 8032's first test key. There is no live test: no Rust crate has a live gate yet.
