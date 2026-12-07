# The views of the Traces page

A view is what Perspective shows on [the Traces page](traces-page.md): a table, a grid or a chart, its groups,
filters, sorts and new columns. The Views menu, next to Refresh, lists the starter views, then the views saved in this
browser. The page opens on Summary the first time, and on the view left open after that. The views are made in
`frontend/src/pages/traces/lib/starter_views.js`.

## Starter views

Five fixed views (`fixedViews`), over `shown_runs` (the `runs` table, its columns named in words), one row per job run or API call. Durations and waits are in seconds. Days
and weeks are UTC days, as the day files are. A week starts on Monday (ISO 8601, and DuckDB's own `date_trunc`), and
every view names a day or a week by its first day's date, such as `2026-11-30` (`daySql`, `weekSql`). The name is text,
not a date: a chart puts a date on a time axis, in the browser's own time, with marks of its own, which did not fall
where the weeks start.

Perspective names each column in words, in the user's language (`lib/columns.js`): "Duration (s)", "Started by",
"Trace ID". A value the page already names is in words too: a kind is "Job run" or "API call", and who started a run
is "Scheduler", "API key", and so on. A run's `span_id` is left out. A saved view keeps each column by its key, the name its table gives it
(`operation`, `start_time`), and opens with the names of the user's language now.

| View | What it shows |
| --- | --- |
| Summary | A grid by kind (job or call), with a total: runs and calls, failed, the 95th percentile of the duration and of the jobs' wait in the queue. |
| Runs a week | Bars of runs and calls a week, split by kind. |
| By operation | The Summary's numbers for each operation, most runs first. An operation is a root span's `code.function.name`. |
| Failures a day | Bars of the failed runs and calls a day, split by kind. |
| Run list | Every run and call, newest first. A click on a row opens it in the drawer. |

## Item views

An item is any span with a parent ([Traces](traces.md#recording-items)). Perspective reads them in `shown_items` (the
`items` view, its columns named in words), one row per item of the loaded runs.

Hub Core names no item and no field. After each load the page finds them in the loaded items (`ITEM_FIELDS`): each
item name, and each key of the items' `attributes`, with how many items have it and how many values it has. A key gets
a view (`itemViews`) when it has 2 to 20 values, and fewer values than items (a key with a value of its own on each
item is an id). The view shows the items of that name a day, split by the key's value in words (`no_reply_needed` is
"No reply needed"). There are at most 12, the keys most items have first.

A view's name is made from the item name and the key, in words: the item `acme_custom.mail.draft_reply` with the key
`acme.mail.outcome` is "Draft reply by mail outcome". A key of three parts or more starts with whose it is, which is
left out. A company names its keys, lets them through its allow-list ([Traces](traces.md#the-allow-list)), and the
views show on the next load.

An item's attributes are JSON text. A new column in Perspective reads a key with `->>`, such as
`"Attributes" ->> '$."acme.mail.outcome"'`.

## Saved views

"Save what is on screen as a view…" in the Views menu saves Perspective's own config (`viewer.save()`) under a name:
the table, the plugin, the columns, groups, filters, sorts and new columns. It does not keep the open settings panel,
the theme, or the date range. With a saved view open, the dialog saves changes or saves a new one. The menu renames or
deletes a saved view. A save never changes a starter view: it makes a saved view.

Views are kept in this browser, per site and user, under `hub_erp.traces.views.<site>.<user>` (version 2). The views of
version 1, the old Items card's, are not read. `lib/views.js` is the only code that knows where: the page calls its
`list`, `load`, `save`, `remove`, `lastOpen` and `rememberOpen`, all async. A store on the server (a DocType for shared
views) can take its place with the same 6 calls, and no other change. What is kept is read as outside data: an entry
that is not a view is dropped. When the browser will not keep a view (storage full or turned off), the save dialog says
so.
