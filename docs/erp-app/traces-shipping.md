# Shipping traces

A nightly job ships each site's spans of job runs and API calls ([Traces](traces.md)) to the site's S3 bucket
(`erp-app/hub_erp/hub_erp/traces/ship.py`). It runs in the framework's `daily_long` event, once per site. It
never edits the framework's live log: it rotates it, as logrotate does, ships the closed files, then deletes them.
The stack's own programs' spans ship into the same day files ([outside spans](traces-outside.md#shipping-and-size-caps)).

## The flow

1. **Rotate.** Under the framework's own `monitor_flush` file lock, the job renames `logs/monitor.json.log` to
   `logs/traces/monitor.json.log.<UTC time>` (`traces/monitor_log.py`). The framework's next flush starts a
   new live file. The lock means no flush is lost: a flush that waits for it writes after it.
2. **Ship.** For each closed file, the job takes this site's job lines and kept API calls
   ([API calls](traces-calls.md)), one UTC day at a time. Any other request line is never shipped. The converter (`traces/convert.py`) turns them into OTLP JSON spans, and DuckDB flattens them into one
   zstd Parquet file, one row per span (`traces/parquet.py`).
3. **Upload.** The file goes to `traces/v3/<site>/<YYYY>/<YYYY-MM-DD>.parquet` in the bucket of S3 Integration
   Settings ([S3](s3.md)), through the S3 app's own client. The day's file already in the bucket is merged in, one row
   per span, so a day in two closed files, or shipped twice, gives one file. A span sent twice in one batch is kept
   once too, on every write. A day's file can grow on a later night.
4. **Check, then delete.** The job reads the size the bucket holds. When every day of a closed file matches, the site
   records the file as shipped, in a side file next to it (`<closed file>.sites.json`). A closed file holds the
   lines of every site of the bench, so it is deleted once every site with a job line or an API method call (not a
   404) in it has shipped it. This does not use any one site's `hub_erp_recorded_methods`, since another site's list
   can keep a call this one does not. A site that is no longer on the bench does not hold it.

## The columns

A day file holds OpenTelemetry's own data model only, so any span is stored the same way, the ERP's or another
system's. No column needs a key only Hub Core writes. The columns keep OpenTelemetry's names in snake_case:

| Column | Holds |
| --- | --- |
| `trace_id`, `span_id`, `parent_span_id` | The ids, in hex. A root span has no parent id |
| `name`, `kind`, `status_code` | The span's name, its kind (1 Internal, 2 Server, 3 Client, 4 Producer, 5 Consumer) and status (0 unset, 1 OK, 2 error) |
| `start_time`, `end_time` | UTC, in nanoseconds |
| `service_name`, `service_namespace`, `service_version`, `deployment_environment_name` | Lifted from the resource, for fast filters |
| `scope_name`, `scope_version` | The instrumentation scope. The ERP's own spans have `hub_erp.traces` |
| `error_type` | `error.type`, else the `exception.type` of the span's first `exception` event |
| `resource_attributes`, `attributes` | Every key, as a map of text. A text, number or yes/no is its text. An array or a map is JSON text, such as `["paid",2]`, three levels deep; deeper it keeps its OTLP JSON. A key with no name is left out, and a key that repeats keeps its first value |
| `events` | A list of each event's `time`, `name` and `attributes` (a map, as above) |
| `links` | A list of each link's `trace_id` and `span_id` |

A job's or a call's method is `attributes['code.function.name']`, and the site is the folder. The ERP's own spans
have no events, so `events` holds nothing the [allow-list](traces.md#the-allow-list) does not keep. The layout
folder (`v3`) changes when the columns do.

## Retention and size caps

| The site's bucket | A closed file is kept |
| --- | --- |
| None: no S3 app, or no bucket name in S3 Integration Settings | 2 days. Nothing is uploaded. |
| Set, and the upload works | Until every site in it has shipped it |
| Set, but the upload fails | 7 days, tried again each night. Each failed night writes one Error Log that names the days still waiting. A file deleted with job runs or API calls still unshipped writes one more. |

An hourly job (`monitor_log.check_size`) keeps the files from filling the disk:

- The live file is rotated early when it grows past 200 MB. The closed file is shipped the next night.
- All closed files together hold at most 1 GB. Past that, the oldest are deleted first, and one Error Log says so.

Request lines stay in the closed files until the files are deleted, at most 7 days.

A site whose scheduler is paused (`bench disable-scheduler`, or maintenance mode) while its jobs still run never
records the shared closed files, so they are kept the full 7 days.

## Retention in the bucket

A day file stays 400 days. Site setup adds a lifecycle rule to the bucket (`traces/bucket.py`): ID
`hub-core-traces`, prefix `traces/`, delete 400 days after upload, and on a versioned bucket delete an old
version a day later. It keeps the bucket's other rules.

When the bucket's S3 API takes no lifecycle rule, setup prints `set the rule by hand`. On Backblaze B2, open the
bucket's **Lifecycle Settings** in the B2 web console, keep its other rules, and add a custom rule:

| Field | Value |
| --- | --- |
| File path (`fileNamePrefix`) | `traces/` |
| Days till hide (`daysFromUploadingToHiding`) | 400 |
| Days till delete (`daysFromHidingToDeleting`) | 1 |

## What can be lost

The accepted losses are the ones in [Traces](traces.md#the-monitor): a process killed hard, and lines still in
Redis when Redis restarts. Past that, a line is lost only when something else is broken, and each loss is in the Error
Log: a bucket that fails for 7 days, or closed files past their size cap. A failing bucket warns first: each failed
night writes one Error Log, so it can be fixed before day 8.
