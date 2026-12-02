# Job spans

`hub_erp` records job work as OpenTelemetry spans and writes them to local files
(`erp-app/hub_erp/hub_erp/job_events/`). A span is one unit of work with a start, an end, and an OK or an
error. The files use the standard OTLP JSON encoding, so there is no shape of our own. A later nightly job ships the
closed day files to the site's S3 bucket and deletes them; a page reads them from there. This page covers only
the writing.

## What every job gets

Nothing to add. Every background job run is one span, from the app's `before_job` and `after_job` hooks
(`spans.start_job_run`, `spans.end_job_run`):

- The span's name and `code.function.name` are the job's dotted method, such as `hub_erp.coverage.restamp_all`.
  The page filters on it. A job with no dotted name (a lambda) is `unnamed job`.
- `hub_core.site` is the site the job ran for.
- The status is OK, or ERROR with `error.type` when the job raised. `error.type` is the exception's class, such as
  `KeyError` or `frappe.exceptions.ValidationError`. The exception's message is never recorded.
- A try that the framework retries after a deadlock is not recorded. The last try is.

## What a job adds for its items

A job that wants a span per item wraps each item in `job_span`:

```python
from hub_erp.job_events import job_span

for message in messages:
	with job_span("acme_custom.mail.draft_reply", {"gen_ai.request.model": model}) as span:
		reply = draft(message)
		span.set_attribute("acme.mail.outcome", "drafted")
```

- The span ends OK, or ERROR with `error.type` when the block raises. The error still reaches the job.
- A `job_span` inside a job run is a child of the run's span. A `job_span` inside another is its child, for steps.
- The name and every attribute key must be on the allow-list (below). A name that is not on it records no span,
  and the name is logged. A key that is not on it is dropped.

## The allow-list

The day files go to a bucket and then to a browser, so the allow-list keeps personal data out in code:

- No span name or attribute may hold an email address, a name, a phone number, a subject, a body or free text.
  Use counts, outcomes, model names, and a record's name (an ERP document ID) when the job needs a link.
- A text value is cut to 128 characters. A text that holds an email address is dropped.
- A value is a text, a number or a yes/no. Any other value is dropped.

Attribute names follow OpenTelemetry. A semantic convention key is used where one applies: `error.type`,
`code.function.name`, and the `gen_ai.*` keys of the GenAI conventions for a model call (those keys are still in
development and may be renamed). Our own keys start with the application's name, as OpenTelemetry's naming
guidance asks of an application (a reverse domain is only for names shared across companies and vendors). The
prefix names whoever defines the attribute:

- Hub Core's own keys start with `hub_core.`. The prefix is one constant, `PREFIX` in `job_events/names.py`.
  Hub Core's allow-list is the `ATTRIBUTES` dict in the same file: `*` lists the keys every span may carry, and
  each other entry lists the keys of one span name.
- A company app that defines keys of its own prefixes them with its own app name (for example `acme.`), and adds its
  span names and keys in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_job_span_attributes = {
	"acme_custom.mail.draft_reply": ["acme.mail.outcome", "gen_ai.request.model"],
}
```

The company itself is never in an attribute name. It is in the resource, `service.namespace` (below).

## The files

- Folder: the bench's `logs/job-events/<YYYY-MM-DD>/` (UTC day). File: `<host>-<pid>.otlp.jsonl`, one per process
  per day. A worker that forks a process per job makes one file per job run.
- Each line is one OTLP JSON `ExportTraceServiceRequest`: one span with its resource and scope. Ids are hex, as
  the OTLP JSON encoding says.
- Each span is written when it ends, at once (`SimpleSpanProcessor`). A batch in memory dropped spans in a burst,
  and a killed worker would lose it.
- A file holds at most 50 MB. Past that, the process's spans of that day are dropped and logged once (the
  first drop of each file is logged).
- A span that cannot be written is logged. Nothing here raises into the job.

## The resource

The resource says which program wrote the spans. It reads OpenTelemetry's own environment variables:

| Variable | Gives |
| --- | --- |
| `OTEL_SERVICE_NAME` | `service.name`; `hub-erp` when not set |
| `OTEL_RESOURCE_ATTRIBUTES` | More resource attributes, such as `service.namespace=<stack>` and `deployment.environment.name=prod` |

`service.version` is the `hub_erp` version.

## The libraries

The OpenTelemetry Python tracing API and SDK are Stable; logs are not, which is why these are spans. The versions
are pinned exactly in `erp-app/hub_erp/pyproject.toml`. The ready-made file exporters are not stable, so the writer
(`job_events/writer.py`) is a small `SpanExporter` of our own. It encodes with the stable `encode_spans` of
`opentelemetry-exporter-otlp-proto-common` and protobuf's `MessageToDict`, then writes the ids in hex.

The framework's own monitor (`monitor: 1`) is not used: it is not OpenTelemetry, it waits in Redis, and its log file
is never cut.
