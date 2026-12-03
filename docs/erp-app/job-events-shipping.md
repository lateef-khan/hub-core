# Shipping job events

A nightly job ships each site's job spans ([Job events](job-events.md)) from `logs/monitor.json.log` to the site's S3
bucket, and cleans the log (`erp-app/hub_erp/hub_erp/job_events/ship.py`). It runs in the framework's `daily_long`
event, once per site.

## The flow

1. The job reads the log and takes this site's job lines of each closed day: a UTC day before today.
2. For each day, the converter (`job_events/convert.py`) turns the lines into OTLP JSON spans. DuckDB flattens them into
   one zstd Parquet file, one row per span (`job_events/parquet.py`).
3. The file goes to `job-events/v1/<site>/<YYYY>/<YYYY-MM-DD>.parquet` in the bucket of S3 Integration Settings
   ([S3](s3.md)), through the S3 app's own client. The day's file already in the bucket is merged in, one row per span,
   so a day shipped again (a late line, or a second run) gives the same file.
4. The job reads the size the bucket holds. Only when it matches are that day's lines taken out of the log.

The columns keep OpenTelemetry's own names in snake_case: `trace_id`, `span_id`, `parent_span_id`, `name`, `kind`,
`start_time`, `end_time`, `status_code`, `service_name`, `service_namespace`, `service_version`,
`deployment_environment_name`, `scope_name`, `scope_version`, and the full `resource_attributes` and `attributes`
as maps of text. Three are lifted for fast filters: `job` (`code.function.name` of the job run), `site` and
`error_type`. An item's row carries the `job` and `site` of its run. The `v1` folder changes when the columns do.

## The local log

The framework appends to `logs/monitor.json.log` and never deletes from it. It is one file for every site of the
bench. Hub Core rewrites it under the framework's own `monitor_flush` file lock (`job_events/monitor_log.py`), so a
flush is never lost: a flush that waits too long fails and writes later, because the framework keeps its lines in
Redis until a flush is done.

Each nightly run keeps only job lines. It drops:

- Every request line: they hold the visitor's IP address.
- A line that is not a monitor line.
- This site's lines it shipped.
- This site's lines older than the days below. The lines of other sites stay for their own site's job.

| The site's bucket | Job lines kept (today included) |
| --- | --- |
| None: no S3 app, or no bucket name in S3 Integration Settings | 2 days. Nothing is uploaded. |
| Set, but the upload fails | 7 days, tried again each night. Each failed night writes one Error Log. Older ones are dropped with one more Error Log. |

The file has a size cap of 200 MB. `items.flush_now` checks it after each job, and so after the framework's own
flush, which is a job too. Past the cap, the oldest lines are dropped down to 150 MB, and one Error Log says so.

## Retention in the bucket

A day file stays 400 days. Site setup adds a lifecycle rule to the bucket (`job_events/bucket.py`): ID
`hub-core-job-events`, prefix `job-events/`, delete 400 days after upload, and on a versioned bucket delete an old
version a day later. It keeps the bucket's other rules.

When the bucket's S3 API takes no lifecycle rule, setup prints `set the rule by hand`. On Backblaze B2, open the
bucket's **Lifecycle Settings** in the B2 web console, keep its other rules, and add a custom rule:

| Field | Value |
| --- | --- |
| File path (`fileNamePrefix`) | `job-events/` |
| Days till hide (`daysFromUploadingToHiding`) | 400 |
| Days till delete (`daysFromHidingToDeleting`) | 1 |

## What can be lost

The one accepted loss is the one in [Job events](job-events.md#the-monitor): a process killed hard writes no line.
Past that, a line is dropped only when something else is broken, and each drop is in the Error Log: a bucket that
fails for 7 days, or a log that reaches its size cap. A bucket that fails gives a warning first: each failed night
writes one Error Log that names the days still waiting, so it can be fixed before day 8.
