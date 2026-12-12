# The intent router's turns: where to find them

Each turn of a company's intent router leaves the same facts in two places: a span on its trace, and one JSON line
in the log of the `agno` container. They hold names from the company's router folder, scores and seconds. They
never hold the caller's words, name, phone number or e-mail, a call or chat id, or a transfer's note. Hub Core ships
no dashboard and no alert for them: use the tool you already have.

The code is `agno-image/hub_agno/intent/telemetry.py`, and the facts are `types/turn_record.py`.

## The span

The span is named `intent_router.turn`. It starts when the step that answers the turn starts and ends when the turn
ends, so its length is the turn's. It is a child of Agno's own span for the workflow run.

It goes out the way the image's other traces do: over OTLP/HTTP to `OTEL_EXPORTER_OTLP_ENDPOINT`
(`AGNO_OTEL_ENDPOINT` in the stack's secrets). Pointed at the ERP's Alloy, it reaches the ERP's Traces page and the
day files in S3 ([Traces: the stack's own programs](../erp-app/traces-outside.md)). The ERP keeps only the
attributes on its allow-list, and these are on it (`OUTSIDE_ATTRIBUTES` in `traces/names.py`). A test of the image
fails when one is not.

| Attribute | Holds |
| --- | --- |
| `hub_core.router.name` | the workflow's name, such as `intent-router` |
| `hub_core.router.channel` | `voice` or `text` |
| `hub_core.router.intent` | the intent the classifier chose, or the folder's fallback label |
| `hub_core.router.score` | the classifier's score for it, 0 to 1 |
| `hub_core.router.route` | how the turn answered: `answer` (a template), `ask` (a question) or `agent` |
| `hub_core.router.first_turn` | true for the first turn of a call or chat |
| `hub_core.router.transfer.department` | the department, when the turn puts the caller through |
| `hub_core.router.transfer.by` | `router` (its rules) or `agent` (the agent chose) |
| `hub_core.router.unclear` | true when an agent turn on no intent could only ask |
| `hub_core.router.first_words_seconds` | seconds from the start of the turn to the first words the caller may hear |
| `hub_core.router.turn_seconds` | seconds the whole turn took |
| `error.type` | on a failed turn: the exception class, `TimeoutError` for an agent past its 25 s |

A failed turn has the status ERROR, `error.type`, no `route` and, when it said nothing, no first words. The run fails
and the channel puts the caller through to a person ([The ERP's Agno client](erp-client.md)).

## The log line

One line on the container's standard output for each turn, from the logger `hub_agno.intent.turns`. Docker keeps it
like any other line, and the server's log shipper sends it with the container's other lines. Its fields are the
attributes above, with the names of `TurnRecord`:

```json
{"event": "intent_router_turn", "router": "intent-router", "channel": "voice", "intent": "service_repair", "score": 0.97, "route": "answer", "first_turn": true, "transfer_department": "service", "transfer_by": "router", "unclear": false, "error_type": null, "first_words_seconds": 0.25, "turn_seconds": 0.5, "failed": false}
```

`failed` is true when `error_type` is set. A field with no value is `null`. Select the lines by `"event":
"intent_router_turn"`.

## Counting from them

Both records are one per turn, so a count is a count of records:

- Calls: the turns with `first_turn` true.
- Turns, by `intent` or by `route`: all turns.
- Kept calls: the calls whose turns have no `transfer_department`. Transfers by department: group on it.
- Unclear turns per call: the turns with `unclear` true over the calls.
- Time to the first words, by `route`: the percentiles of `first_words_seconds`.

## Example alerts

Examples in plain words. Tune each to the company's own numbers.

- **A turn failed.** Any line with `failed` true. A caller was put through with the channel's own note: look at the
  model provider and the ERP.
- **The agent is slow.** The 95th percentile of `first_words_seconds` for `route` `agent` is over 3 seconds across
  30 minutes.
- **Callers are not understood.** More than 1 call in 5 has an `unclear` turn across an hour.
- **Many calls go to a person.** The share of calls with a `transfer_department` is far above its usual level across
  a day.

An alert that reads the log lines needs no change in the router. One that reads the spans needs the traces to reach a
tool that can query them.
