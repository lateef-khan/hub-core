# Reading job events

Two whitelisted ERP methods give a page the job spans of the site it runs on (`erp-app/hub_erp/hub_erp/job_events/api.py`).
The page loads the day files from the bucket ([Shipping job events](job-events-shipping.md)), adds the spans not
shipped yet, and merges them in the browser. The page is not built yet: today the Desk page `job-events` is an empty
shell (`hub_erp/page/job_events/`).

## Who may ask

A user may call both methods when the user may open the `job-events` page, by the framework's own page permission
(`Page.is_permitted`). The page ships with the role System Manager only. Any other user gets a permission error.

To let another role see job events, a System Manager does this in the ERP:

1. Open **Role Permission for Page and Report**.
2. Set **Set Role For** to Page, and pick the page **Job Events**.
3. Add the role, and save. The framework keeps it as a Custom Role, so a later migrate does not remove it.

The role then opens the page and calls both methods. Removing the role from the list takes the access away.

## `get_day_links(from_date, to_date)`

Both dates are `YYYY-MM-DD` texts, and both days are included. The range is at most 92 days: a longer one, one that
ends before it starts, or a date that is not a `YYYY-MM-DD` text is refused with a message.

```json
{"has_bucket": true, "days": [{"day": "2026-12-01", "url": "https://..."}]}
```

- `days` holds the days of this site that have a file in the bucket, oldest first. A day with no file is left out.
- `url` is a link for a plain GET of the day's Parquet file. It works for 300 seconds. The page reads it with
  `fetch()` (a HEAD request on it fails, because the link is signed for GET).
- With no bucket (no S3 app, or no bucket name in S3 Integration Settings, [S3](s3.md)) the reply is
  `{"has_bucket": false, "days": []}`. A bucket that cannot be read is refused with a message, and the log keeps the
  S3 error code only.

A reply holds no bucket key or secret by itself. A link names the bucket's file, as a link must, so it is not logged.

## `get_live_events()`

```json
{"requests": [{"resourceSpans": ["..."]}], "truncated": false}
```

- `requests` are this site's job spans not shipped yet, oldest first, as OTLP JSON
  `ExportTraceServiceRequest`s, one per job run: the same shape [the converter](job-events.md#the-converter) gives
  the nightly job. The page flattens them the way the nightly job flattens a day.
- They come from the live monitor log, and from the closed files this site has not recorded as shipped. A file
  recorded with no bucket counts as not shipped. A job line in two files is sent once.
- Request lines are never sent: they carry the visitor's IP address.
- The reply is cut at 20 MB of JSON, and `truncated` is then `true`. The runs sent are the oldest ones.

The newest minutes can be missing. The framework keeps a job's line in Redis until its own scheduled flush
(every few minutes) appends it to the live log ([Job events](job-events.md#the-monitor)), and this method reads the
log only.
