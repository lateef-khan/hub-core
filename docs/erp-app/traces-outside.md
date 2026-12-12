# Traces: the stack's own programs

Besides its own job runs and API calls ([Traces](traces.md)), the ERP's Traces page shows the traces of the stack's
other programs: the hub program, Open WebUI and Agno. They send them over OTLP to the ERP app's own Alloy, which
posts them to the ERP. The ERP cleans them, keeps them in a log of the site, and ships them with its own spans into
the same day files ([Shipping traces](traces-shipping.md)). The page shows them the same way
([Spans of any system](traces-spans.md)).

## The way in

1. A program sends OTLP/HTTP to `http://erp-otlp:4318`: the ERP app's Alloy, the `otel` service of
   `hub/erpnext/compose.yaml`, with its pipeline in `hub/erpnext/otel.alloy`. It is on the stack's edge network,
   publishes no port and has no tunnel route, so only the stack's own containers reach it. It is off until
   `ERPNEXT_OTEL_RECEIVER` is true ([template/hub/README.md](../../template/hub/README.md#send-the-apps-traces-to-the-erp)).
2. Alloy batches the spans and posts each batch as OTLP JSON to `hub_erp.traces.receive` through the ERP's nginx
   (`http://erpnext:8080`), which names the one site. It signs in as the trace sender (below). Metrics are taken
   and dropped.
3. The method (`traces/outside.py`) checks the body with a pydantic model (`traces/types/otlp_request.py`), cleans
   it with the privacy rules (below), and appends it as one line to `logs/otlp/<site>.json.log`
   (`traces/outside_log.py`). A raw span never reaches a disk.
4. The nightly job rotates that log and ships it (below). Until then, `get_live_events` sends the site's unshipped
   outside spans after its runs and calls, each span once ([Reading traces](traces-reading.md)).

The monitor never keeps a call of `receive` as an API call ([API calls](traces-calls.md)): each batch would be one
more trace.

## The answers

They follow OTLP/HTTP, so Alloy knows which batches to send again:

| Case | Answer | Alloy |
| --- | --- | --- |
| Taken | 200 | done |
| The caller is not the trace sender | 403 | drops it |
| Not an OTLP JSON trace request: a bad id, time or kind | 417 | drops it |
| Past 8 MB | 413 | drops it |
| The site's log is full (below) | 503 | sends it again |
| The ERP does not answer | none | sends it again |

Alloy sends a batch again for up to 30 minutes, longer than `prod-update` keeps the ERP down. Its batches wait in
memory, so a restart of Alloy, or an ERP down for longer, loses them.

## What is kept

The privacy rules live in `traces/privacy.py`, next to the rules for the ERP's own items, so they have one home.
They follow [the allow-list](traces.md#the-allow-list):

- **Attributes:** only a key on `OUTSIDE_ATTRIBUTES` (`traces/names.py`), or one an app's
  `hub_erp_span_attributes` hook allows for every span (`*`) or for the span's name. The list holds OpenTelemetry
  keys that name a kind, a piece of code or a count: the HTTP method, route, status code and body size; the
  database system, operation and collection; the messaging system, operation and destination; the RPC system,
  service and method; `error.type`, `code.function.name`, and the GenAI operation, provider, models, token counts,
  tool and agent names, and the `hub_core.router.*` keys of the intent router's turns
  ([The router's turns](../agno/router-turns.md)). A full URL, a query, a message body or a user is never on it.
- **Values:** a text, a number or a yes/no. A text is cut to 128 characters, and one that holds an email address
  is dropped. An array, a map or bytes is dropped.
- **Name:** cleaned as a value; one that is refused is `unnamed span`.
- **Resource:** only `service.*`, `telemetry.sdk.*` and `deployment.environment.name`. `host.name` can name a
  person's laptop.
- **Events:** only `exception` events, with only their `exception.type`. Never the message or the stack trace.
- **Status:** the code only, never the message. **Links:** the ids only.
- **Scope:** its name and version. A scope named `hub_erp.traces`, the ERP's own, is emptied, so an outside span
  never gets the ERP's extras on the page.

## The trace sender

Alloy signs in as `hub-traces@erp.invalid` (`traces/sender.py`). Its one role, `Hub Trace Sender`, has no desk
access and no rights on any document; `receive` is the one method that lets it in. Site setup makes the user while
`ERPNEXT_OTEL_RECEIVER` is true, gives it an API key, and writes `token <key>:<secret>` to `ERPNEXT_OTEL_AUTH` in
`secrets/<env>.env`. A key that is not the user's gets a new one, and setup restarts `otel` with it. While the key is
not true, setup turns the user off, so its key stops working.

## Shipping and size caps

The log is the site's own, so no other site waits for it. The nightly job (`traces/ship.py`) renames the live file
under the site's file lock, puts each span into the day file of the UTC day it starts on, merged with that day's
file in the bucket, one row per span, and deletes the closed file once all its days are in the bucket. A batch Alloy
sent twice is one row.

| The site's bucket | A closed file is kept |
| --- | --- |
| None | 2 days, for the page. Nothing is uploaded |
| Set, and the upload works | Until it is shipped |
| Set, but the upload fails | 7 days, tried again each night. Each failed night writes one Error Log, and a file deleted unshipped writes one more |

The hourly job (`outside_log.check_size`) rotates the live file early past 200 MB. While the live and closed files
together are past 1 GB, `receive` answers 503, and the hourly job writes one Error Log each hour.
