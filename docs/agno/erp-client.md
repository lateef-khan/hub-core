# The ERP's Agno client

`hub_erp/external_api/agno/client.py`: a client of one agent or one workflow of the stack's AgentOS, by its id, on
Agno's own client, `agno.client.AgentOSClient`. Like the other [external API clients](../erp-app/external-api.md), it
reads no setting: the caller passes the address, the run note and the time limits. The ERP uses it through
[The ERP runs an agent by name](erp-jobs.md), which makes the note.

```python
reply = AgnoAgent(url, note, "helper").ask("Where is order 1001?", output_schema=OrderAnswer)
reply = AgnoWorkflow(url, note, "mail-drafter").run(EmailInput(...))
```

- The note is the sign-in, `Authorization: Bearer <note>`. `AgnoAgent.scopes(id)` and `AgnoWorkflow.scopes(id)` give
  the scopes it needs.
- With `output_schema`, Agno asks the model for that JSON shape and the answer is `reply.data`. Check it in code too.
- A workflow's answer is its last step's content: `data` when it is a dict, `text` its JSON.

## One run

1. A new session.
2. Start the run in the background (`background=true`): Agno answers at once with its run id.
3. Poll the run every 2 seconds (`GET /sessions/<session>/runs/<run>`) until it ends.
4. At `answer_seconds` (240 for an agent, 300 for a workflow): cancel it, and fail.
5. `PAUSED` (a step or a tool waits for a person's yes): cancel it, and fail.
6. After a cancel, poll on for up to 20 seconds (`CANCEL_SECONDS`), until the run is no longer `PENDING` or `RUNNING`.
7. Delete the session, always, so the question and the answer do not stay in Agno's database.

Each HTTP call has `call_seconds` (30).

## Why, as a lab on Agno 3.3.0 proved it

| What Agno does | What the client does |
| --- | --- |
| Its run calls are async only, and it keeps one shared connection pool per process, made in the first event loop. A second `asyncio.run` gets "Event loop is closed" | Each call is its own `asyncio.run`, and closes the pool at its end (`aclose_default_clients`) |
| A call that times out gives up, but the run goes on | The run starts in the background, and the client cancels it at the time limit |
| A crash of the AgentOS leaves a run `RUNNING` for ever | The time limit ends the wait |
| With its defaults, a failed step runs 4 times, is skipped, and the run ends `COMPLETED` | A step with `success: false`, also inside a Condition, a Router, a Loop or a Parallel, fails the call. The loader refuses such a step too ([agno-image/README.md](../../agno-image/README.md#workflows)) |
| A cancel stops an agent at its next model turn, not a code step | Nothing more can be done: a workflow the ERP calls has no step whose late run harms anything |
| A cancelled run that ends later saves its run and session again, after a delete made at the cancel | After a cancel, the client waits for the run's end before it deletes the session. A run that stays `RUNNING` (a crashed AgentOS) is deleted at the end of the wait. The wait fits in the note's 60 spare seconds |

`RemoteAgent` does not fit: it sends only its own `Authorization` header.

## Errors

Every error is an `AgnoError`, an `ExternalApiError`. Its text is for a log, and never holds the note or the question.

| What happened | The text |
| --- | --- |
| The AgentOS is down or slow | "Agno could not be reached, or did not answer in time" |
| A bad note (401), a note for another agent or workflow (403), an unknown id (404), an input the workflow's schema refuses (400) | "Agno answered HTTP 404 to POST /workflows/<id>/runs" |
| The run failed | "the run failed: <its reason>" |
| A step failed and Agno went on | "the step <name> failed: <its error>" |
| The time limit | "no answer from Agno in 300 s" |
| A pause for a yes | "the run waits for a person's yes, which a background run cannot give" |
| An empty answer | "the answer is empty" |

## Packages

`hub_erp`'s dependencies pin `agno` at the version of `agno-image/requirements.in`, and `fastapi`, which `agno.client`
imports. `scripts/check-agno-pin.sh` fails CI when the two Agno pins differ. Importing Agno takes about a second, so a
module that `hooks.py` loads does not import the client.

## Tests

`external_api/agno/__tests__/test_client.py` runs the client against a real AgentOS of the pinned Agno on `127.0.0.1`,
with a fake model and SQLite (`lab_agent_os.py`): an agent's answer in a shape, a workflow's answer, two calls in a row,
a skipped step, a failed run, the time limit with the session gone after the late step ends, a run that stays
`RUNNING` after its cancel, a pause, the session deleted, a bad note, a note for another workflow, an
unknown id and an AgentOS that is down.
