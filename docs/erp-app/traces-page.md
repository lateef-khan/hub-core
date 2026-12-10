# The Traces page

The Desk page **Traces** (`/app/traces`, System sidebar, Jobs) shows the traces of the site it runs on: today its
background job runs and [API calls](traces-calls.md). It reads the day files of the bucket and the spans not shipped yet with the two calls of [Reading traces](traces-reading.md),
and queries them in the browser with DuckDB-WASM. It reads every span by OpenTelemetry's own data model and semantic
conventions only, so a span of another system shows the same way as the ERP's ([Spans of any system](traces-spans.md)). It is a UI-kit page ([The UI-kit pages](frappe-ui-pages/index.md)):
`frontend/src/pages/traces/`, mounted by `hub_erp/page/traces/traces.js`.

## What it shows

- **The header:** the date range (Today, 7 d, 30 d, 90 d, 1 y, or two days picked), the view open, the Views menu,
  the cache's size and Refresh. Days are UTC days, as the day files are. The page opens on the last 7 days the first
  time, and on the user's last choice after that (kept in the browser).
- **Perspective** ([perspective-dev](https://perspective-dev.github.io), Apache-2.0) fills the rest of the page: a grid
  or a chart, and its own settings panel to pick the table, the groups, splits, filters, sorts, new columns (DuckDB SQL)
  and the chart. Its aggregate menu also has the median and the 95th percentile (`p95`). It lists three tables, with
  their columns named in words ([The views](traces-views.md#starter-views)): `memory.shown_runs`, one row per trace, its
  first entry span (below), `memory.shown_items`, one row per other span of those traces, and `memory.shown_spans`, one row
  per span that starts in the range, also one whose parent is not loaded. It opens on a view: see
  [The views of the Traces page](traces-views.md).
- **The trace, in a drawer** at the side, on a click on a row with a Trace ID, such as the Trace list's.
  Perspective stays in view; Escape closes it. The drawer ends where the page ends, at the [Ask AI panel](ask-ai/index.md) when
  it is open. The page keeps the drawer's room free when it is at least 60rem wide; when it is narrower (as with the panel
  open), the drawer covers the page's right side, so the page keeps a usable width. It shows the trace's first entry
  span: its span kind, the error type (the message is never recorded, [Traces](traces.md#the-allow-list)), the HTTP
  request and answer when it has OpenTelemetry's HTTP attributes, the duration, the service, the trace id, each child
  span on the time line, and its events and attributes. An ERP row also shows its ERP kind, who started it, a job's
  wait and, for a call, what is never stored. A failed ERP run or call links to its Error Log: the list filtered on
  `trace_id`, which is the framework's request id (a job's uuid, a call's `hub_core.request_id`). Any other row has no
  Error Log link.

## Perspective on the page's DuckDB

Perspective runs on the page's own DuckDB (`lib/perspective.js`). Its DuckDB server
(`DuckDBHandler`) turns each view into SQL on a connection of its own, and lists only `memory.shown_runs`, `memory.shown_items` and `memory.shown_spans`: `runs`, `items` and `range_spans` as views with their columns named in words (`lib/columns.js`). Only Perspective's
viewer is loaded, not its engine. Perspective keeps the result of the view on screen as a DuckDB temporary table, and
drops it when the view changes. The Trace list on a year holds about 340 MB that way while it is open.

When the loaded data changes, a new viewer takes the old one's place with the same view, so Perspective asks DuckDB
again. Its colors follow the UI kit's tokens, light and dark, through Perspective's CSS variables
(`perspective.css`). Its grid, settings panel and charts have the page's font, the Desk's own (`--font-stack`), or the
UI kit's where there is none (`--hub-ui-font`, `src/shared/style.css`).

## One set of spans

The page merges the day files and the spans not shipped yet into one set, with no "live" part of its own:

- A request not shipped yet counts only for a day that has no day file loaded (`lib/live.js`). Until a day's file is
  loaded, that day's spans not shipped yet stand in for it.
- A span a day file already has (the same trace and span id) is dropped from the spans not shipped yet (`lib/duck.js`).
- When `get_live_events` says `truncated`, the page warns that the newest traces are missing until the night's ship.
  The traces of the last few minutes can be missing too ([Reading traces](traces-reading.md#get_live_events)).

## Loading a range

How the page loads a wide range a chunk at a time, how long its tables take on a year, and the browser's cache of day
files: see [Loading a range on the Traces page](traces-page-loading.md).

## Who may open it

The page's role list ([Reading traces](traces-reading.md#who-may-ask)). A user without the role gets the
framework's own "not permitted" screen: from the framework's page loader, or, when the role is taken away while the
page is open, from the app, which hands a `PermissionError` from either call to `frappe.show_not_permitted`.

## DuckDB's files and the bucket's CORS rule

What the build puts next to the page, and the one rule the bucket needs: see [The Traces page: files and bucket rule](traces-page-files.md).
