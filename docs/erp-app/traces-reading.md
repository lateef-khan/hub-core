# Reading traces

Two whitelisted ERP methods give a page the spans of job runs and API calls of the site it runs on (`erp-app/hub_erp/hub_erp/traces/api.py`).
The page loads the day files from the bucket ([Shipping traces](traces-shipping.md)), adds the spans not
shipped yet, and merges them in the browser: see [The Traces page](traces-page.md).

## Who may ask

A user may call both methods when the user may open the `traces` page, by the framework's own page permission
(`Page.is_permitted`). The page ships with the role System Manager only. Any other user gets a permission error.

To let another role see traces, a System Manager does this in the ERP:

1. Open **Role Permission for Page and Report**.
2. Set **Set Role For** to Page, and pick the page **Traces**.
3. Add the role, and save. The framework keeps it as a Custom Role, so a later migrate does not remove it.

The role then opens the page and calls both methods. Removing the role from the list takes the access away.

## `get_day_links(from_date, to_date)`

Both dates are `YYYY-MM-DD` texts, and both days are included. A range of any length is allowed, and a range that
ends before it starts, or a date that is not a `YYYY-MM-DD` text, is refused with a message. A call answers for at
most 92 days from `from_date`, one chunk. A wider range comes in chunks, and the page asks for the next one:

```json
{"has_bucket": true, "next_from": "2026-04-03",
 "days": [{"day": "2026-01-01", "url": "https://...", "etag": "9b2cf5...", "size": 18231}]}
```

- `days` holds the days of this chunk that have a file in the bucket, oldest first. A day with no file is left out.
- `next_from` is the day the next chunk starts on. The page calls again with it as `from_date` and the same
  `to_date`, until `next_from` is `null`. A reply with `next_from` set can have no days: that stretch has no file.
- `etag` and `size` are the file's version tag, as the bucket lists them. A day's file can grow on a later night
  ([Shipping traces](traces-shipping.md#the-flow)), and then its tag changes. The page keeps the files it
  has downloaded in the browser's storage under their day and tag, and downloads a day again only when the tag
  differs. Only the day, the tag and the link leave the ERP: never the bucket key or a credential.
- `url` is a link for a plain GET of the day's Parquet file. It works for 300 seconds, so the page uses it at once.
  It reads it with `fetch()` (a HEAD request on it fails, because the link is signed for GET).
- With no bucket (no S3 app, or no bucket name in S3 Integration Settings, [S3](s3.md)) the reply is
  `{"has_bucket": false, "days": [], "next_from": null}`. A bucket that cannot be read is refused with a message,
  and the log keeps the S3 error code only.

A link names the bucket's file, as a link must, so it is not logged.

## `get_live_events()`

```json
{"requests": [{"resourceSpans": ["..."]}], "truncated": false}
```

- `requests` are this site's spans not shipped yet, oldest first, as OTLP JSON
  `ExportTraceServiceRequest`s, one per job run or kept API call: the same shape [the converter](traces.md#the-converter) gives
  the nightly job. The page flattens them the way the nightly job flattens a day.
- They come from the live monitor log, and from the closed files this site has not recorded as shipped. A file
  recorded with no bucket counts as not shipped. A line in two files is sent once.
- A run can also be in a day file from `get_day_links`: a closed file whose ship failed part way stays not shipped,
  though some of its days are in the bucket. Span ids come from the line, so the page drops a span whose
  `traceId` and `spanId` it already has from a day file.
- A request line is sent only when it is a kept API call, and never with its IP address
  ([API calls](traces-calls.md)).
- After them come the site's spans from the stack's own programs not shipped yet, as the receive method cleaned
  them, each span once ([Traces: the stack's own programs](traces-outside.md)).
- The reply is cut at 20 MB of JSON, and `truncated` is then `true`. The runs sent are the oldest ones.

The newest minutes can be missing. The framework keeps a job's line in Redis until its own scheduled flush
(every few minutes) appends it to the live log ([Traces](traces.md#the-monitor)), and this method reads the
log only.
