# The Job Events page

The Desk page **Job Events** (`/app/job-events`, System sidebar, Jobs) shows the background job runs of the site it runs on. It reads the
day files of the bucket and the runs not shipped yet with the two calls of [Reading job events](job-events-reading.md),
and queries them in the browser with DuckDB-WASM. It is a UI-kit page ([The UI-kit pages](frappe-ui-pages.md)):
`frontend/src/pages/job_events/`, mounted by `hub_erp/page/job_events/job_events.js`.

## What it shows

- **The filter bar**, on top: the date range (Today, 7 d, 30 d, 90 d, 1 y, or two days picked), then Job, Result,
  Error type, Started by and Service. Each list comes from the loaded runs, so a new job shows up with no change to
  the page. Days are UTC days, as the day files are. The page opens on the last 7 days the first time, and on the
  user's last choice after that (kept in the browser).
- **Five numbers:** runs, failed runs, jobs, the 95th percentile of the duration and of the wait in the queue.
- **A chart** of runs a day (a week, past 92 days), OK and failed, with a switch to failures only or to the duration's
  95th percentile. It is UI-kit's `BarChart` (`frappe-ui/charts`, ECharts inside).
- **The table of runs** (TanStack Table), newest first, sortable on started, job, duration, wait and items. A row is one
  job run: the root span of a trace. Its columns are the day files' columns only. There is no queue column: the
  framework's monitor line does not hold the queue.
- **The run, in a drawer** at the side. The table stays in view, and the up and down arrow keys step to the run above
  or below; Escape closes it. It shows the run's error type (the message is never recorded,
  [Job events](job-events.md#the-allow-list)), duration, wait, service, trace id, each item on the run's time line, and
  every attribute. A failed run has a link to the Error Log list, filtered on the job's method (the title the framework
  gives a failed job's Error Log) and on the time from 2 minutes before the run started to 2 minutes after it ended.

## One set of runs

The page merges the day files and the runs not shipped yet into one set, with no "live" part of its own:

- A run not shipped yet counts only for a day that has no day file loaded (`lib/live.js`). Until a day's file is
  loaded, that day's runs not shipped yet stand in for it.
- A span a day file already has (the same trace and span id) is dropped from the runs not shipped yet (`lib/duck.js`).
- When `get_live_events` says `truncated`, the page warns that the newest runs are missing until the night's ship.
  The runs of the last few minutes can be missing too ([Reading job events](job-events-reading.md#get_live_events)).

## A wide range

A range has no cap. The page walks `get_day_links`' cursor a chunk of 92 days at a time (`lib/day_links.js`), and
downloads a chunk's files before it asks for the next, since a link works for 300 seconds. After each chunk it asks
DuckDB again, so the numbers, the chart and the table show what is loaded so far ("so far"), with a strip of the
chunks and a Stop button. After Stop, the page stays "so far" and says how many days are loaded, with Load again.
A day file that cannot be downloaded is left out, and the page says how many are missing, with Try again.

## The browser's cache

The page keeps each day file it downloads in the browser's private file system (OPFS), one folder per site, one file
per day under the file's version tag (`etag`) (`lib/day_cache.js`). A day is downloaded again only when its tag
changed. A site's files take at most 200 MB: past that, the files used longest ago are deleted first. A browser with
no private file system (a private window) downloads every day.

## Who may open it

The page's role list ([Reading job events](job-events-reading.md#who-may-ask)). A user without the role gets the
framework's own "not permitted" screen: from the framework's page loader, or, when the role is taken away while the
page is open, from the app, which hands a `PermissionError` from either call to `frappe.show_not_permitted`.

## DuckDB's files

`bench build` builds the page and runs `frontend/src/pages/job_events/assets.mjs`, which puts next to the page's script
(`public/frontend/job_events/duckdb/`):

- DuckDB-WASM's two engines and their workers, from the pinned `@duckdb/duckdb-wasm` npm package (about 77 MB on disk;
  the browser loads one engine, once, and caches it).
- The `parquet` and `json` add-ons of the same DuckDB version. They are kept in the repo
  (`frontend/src/pages/job_events/duckdb-ext/`), so the build needs no outside host, even if `extensions.duckdb.org`
  goes away. The build checks each SHA-256 and fails on a mismatch. The page points DuckDB at them
  (`custom_extension_repository`), so the browser calls no third party.

When the npm package changes version, follow the steps in the header of `assets.mjs`.

## The bucket's CORS rule

The browser downloads a day file straight from the bucket, from the ERP's page, so the bucket must allow the ERP's
origin. It needs one CORS rule, set once on the bucket that S3 Integration Settings names ([S3](s3.md)). Hub Core does
not set it.

| Field | Value |
| --- | --- |
| Allowed origin | The ERP's own origin, such as `https://erp.example.com` |
| Allowed method | `GET` (Backblaze B2: the operation `s3_get`) |
| Allowed headers | None needed |
| Max age | 3600 seconds |

The page sends a plain GET with no credentials and no range, never a HEAD. On Backblaze B2, set the rule through the S3
API (`PutBucketCors`) or through B2's own API (`b2_update_bucket`), not both: a rule set through B2's own API cannot
be changed through the S3 API.

If the site's pages ever get a fuller Content Security Policy, it must allow `script-src 'wasm-unsafe-eval'`,
`worker-src 'self' blob:`, and the bucket's endpoint in `connect-src`.
