# The Traces page

The Desk page **Traces** (`/app/traces`, System sidebar, Jobs) shows the background job runs and the
[API calls](traces-calls.md) of the site it runs on. It reads the day files of the bucket and the ones not shipped yet with the two calls of [Reading traces](traces-reading.md),
and queries them in the browser with DuckDB-WASM. It is a UI-kit page ([The UI-kit pages](frappe-ui-pages.md)):
`frontend/src/pages/traces/`, mounted by `hub_erp/page/traces/traces.js`.

## What it shows

- **The filter bar**, on top: the date range (Today, 7 d, 30 d, 90 d, 1 y, or two days picked), the kind (All, Jobs,
  API calls), then Operation (a job's or an API call's method), Result, Error type, Started by (scheduler or enqueued for
  a job; API key, OAuth, guest or Desk session for a call) and Service. Each list comes from the loaded data, so a new
  job or method shows up with no change to the page. Days are UTC days, as the day files are. The page opens on the last 7 days the first time, and on the
  user's last choice after that (kept in the browser).
- **Five numbers:** runs and calls, failed, operations, the 95th percentile of the duration, and of the jobs' wait in
  the queue. With All, each count says how many are job runs and how many calls. With API calls only, the last card
  counts the calls refused with a 4xx, which are not failures.
- **A chart** of job runs, API calls and failures a day (a week, past 92 days), with a switch to failures only or to the duration's
  95th percentile. It is UI-kit's `BarChart`.
- **[The Items card](traces-items.md):** items by a field, and saved views.
- **The table** (TanStack Table), newest first, sortable on started, operation, duration, wait and items. A row is one
  job run or API call: the root span of a trace (a call's is of kind SERVER). One column shows a job's wait or a call's
  method and status, a 4xx in amber. There is no queue column: the framework's monitor line does not hold the queue.
- **The run or call, in a drawer** at the side. The table stays in view, and the up and down arrow keys step to the
  row above or below; Escape closes it. The drawer ends where the page ends, at the [Ask AI panel](ask-ai/index.md) when
  it is open. The page keeps the drawer's room free when it is at least 60rem wide; when it is narrower (as with the panel
  open), the drawer covers the page's right side, so the page keeps a usable width. It shows the error type (the message is never recorded,
  [Traces](traces.md#the-allow-list)), a call's request and answer, the duration, a job's wait, the service, the
  trace id, each item on the time line, every attribute, and for a call what is never stored. A failed one links to its
  Error Log: the list filtered on `trace_id`, which is the framework's request id (a job's uuid, a call's
  `hub_core.request_id`).

## One set of runs

The page merges the day files and the runs not shipped yet into one set, with no "live" part of its own:

- A run not shipped yet counts only for a day that has no day file loaded (`lib/live.js`). Until a day's file is
  loaded, that day's runs not shipped yet stand in for it.
- A span a day file already has (the same trace and span id) is dropped from the runs not shipped yet (`lib/duck.js`).
- When `get_live_events` says `truncated`, the page warns that the newest runs are missing until the night's ship.
  The runs of the last few minutes can be missing too ([Reading traces](traces-reading.md#get_live_events)).

## A wide range

A range has no cap. The page walks `get_day_links`' cursor a chunk of 92 days at a time (`lib/day_links.js`), and
downloads a chunk's files before it asks for the next, since a link works for 300 seconds. After each chunk it asks
DuckDB again, so the numbers, the chart and the table show what is loaded so far ("so far"), with a strip of the
chunks and a Stop button. After Stop, the page stays "so far" and says how many days are loaded, with Load again.
A day file that cannot be downloaded is left out, and the page says how many are missing, with Try again.

A chunk's day files go into DuckDB in one insert (`lib/duck.js`, `addDayFiles`): on a year, 7.8 s against 36.6 s for
one insert a file. The runs and calls are a table, `runs`, made again from the spans before the first question after
they change, so once a chunk: about 3 s on a year. A question then takes 25 to 250 ms, against 1 to 2 s on a view,
which would hold DuckDB's one worker and keep the next chunk waiting. On a year the table takes about 600 MB of memory.

## The browser's cache

The page keeps each day file it downloads in the browser's private file system (OPFS), one folder per site, one file
per day under the file's version tag (`etag`) (`lib/day_cache.js`). A day is downloaded again only when its tag
changed. A site's files take at most 200 MB: past that, the files used longest ago are deleted first. A browser with
no private file system (a private window) downloads every day.

## Who may open it

The page's role list ([Reading traces](traces-reading.md#who-may-ask)). A user without the role gets the
framework's own "not permitted" screen: from the framework's page loader, or, when the role is taken away while the
page is open, from the app, which hands a `PermissionError` from either call to `frappe.show_not_permitted`.

## DuckDB's files and the bucket's CORS rule

What the build puts next to the page, and the one rule the bucket needs: see [The Traces page: files and bucket rule](traces-page-files.md).
