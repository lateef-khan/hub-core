# Traces

`hub_erp` records each background job run, each API call from outside the Desk ([API calls](traces-calls.md)), and
their items, with the framework's monitor (`frappe.monitor`), as OpenTelemetry spans (`erp-app/hub_erp/hub_erp/traces/`).
A span is one unit of work with a start, an end, and an OK or an error, in the OTLP JSON encoding. A nightly job ships
them to the site's S3 bucket ([Shipping traces](traces-shipping.md)); a page reads them back
([Reading traces](traces-reading.md)), with [other programs' spans](traces-outside.md).

## The monitor

The framework's monitor writes one JSON line per request and per job run, with `monitor: 1` in the site's config. Hub Core writes that key on every install and migrate (`traces/apply.py`), with the
jobs that rotate `logs/monitor.json.log` and delete it once shipped, because its request lines hold client IP
addresses. Every job run is one line, so one span, with no change to the job. A job line holds:

- `job.method`, the job's dotted method, `job.scheduled` and `job.wait`, its time in the queue (microseconds).
- `timestamp` (UTC) and `duration` (microseconds), `site` and `uuid`.
- `exception`, the class name of the job's error, when the job raised. The message is never in the line.
- `hub_core_items`, the items the job recorded with `record_item` (below).

The framework's `before_job` and `after_job` hooks start and stop the monitor, also when the job fails. The line
waits in a Redis list until the framework's own scheduled flush (`frappe.monitor.flush`, in the scheduler's `all`
event, every few minutes) appends it to `logs/monitor.json.log`.

What can be lost, and is accepted:

- A process that is killed hard (out of memory, say) writes no line, so its job run and its items are not recorded.
- A line still in Redis when Redis restarts, before the framework's next flush: at most a few minutes of runs.

## Recording items

A job that wants a span per item wraps each item in `record_item` (`job_item`, its old name, still works, also from the old module `hub_erp.job_events`):

```python
from hub_erp.traces import record_item

for message in messages:
	with record_item("acme_custom.mail.draft_reply", {"gen_ai.request.model": model}) as item:
		reply = draft(message)
		item.set_attribute("acme.mail.outcome", "drafted")
```

- The item ends OK, or ERROR with `error.type` when the block raises. `error.type` is the exception's class, such
  as `frappe.exceptions.ValidationError`; never its message. The error still reaches the job.
- Each item goes into the job's monitor line as it starts, so the items done before a crash are kept.
- One job run records at most 1,000 items. Past that, items are not recorded, and a warning is logged once.
- Inside an API method call, an item goes into the call's line the same way ([API calls](traces-calls.md)). With the
  monitor off, or outside both, nothing is recorded.
- The name and every attribute key must be on the allow-list (below). A name that is not on it records no item,
  and the name is logged. A key that is not on it is dropped.

## The allow-list

The spans go to a bucket and then to a browser, so the allow-list keeps personal data out in code:

- No item name or attribute may hold an email address, a name, a phone number, a subject, a body or free text.
  Use counts, outcomes, model names, and a record's name (an ERP document ID) when the job needs a link.
- A text value is cut to 128 characters. A text that holds an email address is dropped.
- A value is a text, a number or a yes/no. Any other value is dropped.

Attribute names follow OpenTelemetry. A semantic convention key is used where one applies: `error.type`,
`code.function.name`, and the `gen_ai.*` keys of the GenAI conventions for a model call (those keys are still in
development and may be renamed). Our own keys start with the application's name, as OpenTelemetry's naming
guidance asks of an application (a reverse domain is only for names shared across companies and vendors). The
prefix names whoever defines the attribute:

- Hub Core's own keys start with `hub_core.`. The prefix is one constant, `PREFIX` in `traces/names.py`.
  Hub Core's allow-list is the `ATTRIBUTES` dict in the same file: `*` lists the keys every item may carry, and
  each other entry lists the keys of one item name.
- A company app that defines keys of its own prefixes them with its own app name (for example `acme.`), and adds
  its item names and keys in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_span_attributes = {
	"acme_custom.mail.draft_reply": ["acme.mail.outcome", "gen_ai.request.model"],
}
```

The old key, `hub_erp_job_span_attributes`, is still read. The company itself is never in an attribute name. It is in the resource, `service.namespace` (below).

## The converter

`traces.convert.convert(lines)` reads the lines of `logs/monitor.json.log` and gives one OTLP JSON
`ExportTraceServiceRequest` per job line and per kept request line:

- The job run is the root span, of kind CONSUMER: its name and `code.function.name` are `job.method` (a job with no dotted name, a
  lambda say, is `unnamed job`). It starts at `timestamp` and lasts `duration`. It carries `hub_core.site`,
  `hub_core.job.wait_us` and `hub_core.job.scheduled`. Its status is ERROR with `error.type` from `exception`, else
  unset, never OK: a job that fails with a database error the framework does not tag (`InternalError`,
  `QueryDeadlockError`, `QueryTimeoutError`, `RetryBackgroundJobError` on its last try) has no `exception`.
- Each item is a child span with its own start, end, status and attributes. An unfinished item ends with the run.
- A kept request line is an API call's span ([API calls](traces-calls.md#a-call-as-a-span)); any other is skipped. A
  line that is not a monitor line is skipped and logged. A line seen twice gives one request.
- The ids come from the line, so converting a line again gives the same spans.

The spans are plain dicts, so no OpenTelemetry package is needed.

## The resource

The converter reads the resource from OpenTelemetry's own environment variables:

| Variable | Gives |
| --- | --- |
| `OTEL_SERVICE_NAME` | `service.name`; `hub-erp` when not set |
| `OTEL_RESOURCE_ATTRIBUTES` | More resource attributes, such as `service.namespace=<stack>` and `deployment.environment.name=prod` |

`service.version` is the `hub_erp` version.
