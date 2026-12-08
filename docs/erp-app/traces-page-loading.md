# Loading a range on the Traces page

How [the Traces page](traces-page.md) loads the day files and the spans not shipped yet into its DuckDB.

## A wide range

A range has no cap. The page walks `get_day_links`' cursor a chunk of 92 days at a time (`lib/day_links.js`), and
downloads a chunk's files before it asks for the next, since a link works for 300 seconds. After each chunk it asks
DuckDB again, so Perspective shows what is loaded so far, with a strip of the chunks and a Stop button. After Stop, the page says how many days are loaded, with Load again.
A day file that cannot be downloaded is left out, and the page says how many are missing, with Try again.

A chunk's day files go into DuckDB in one insert (`lib/duck.js`, `addDayFiles`): on a year, 7.8 s against 36.6 s for
one insert a file. Each trace's first entry span is a row of a table, `entries`, made again from the spans before the first question after
they change, so once a chunk: about 4 s on a year (1.5 million traces, 3 million spans), most of it the anti-join that
finds the spans whose parent is not loaded. It joins the key columns only: over whole rows it ran out of memory. A
question then takes 25 to 250 ms, against 1 to 2 s on a view, which would hold DuckDB's one worker and keep the next
chunk waiting. On a year the table takes about 600 MB of memory. `runs` (the rows of `entries` in the range, one per trace), `items` and
`range_spans` are views, not copies: `items` as a table would take about 290 MB more on a year, and an item view takes
about 2 seconds.

## The browser's cache

The page keeps each day file it downloads in the browser's private file system (OPFS), one folder per site, one file
per day under the file's version tag (`etag`) (`lib/day_cache.js`). A day is downloaded again only when its tag
changed. A site's files take at most 200 MB: past that, the files used longest ago are deleted first. A browser with
no private file system (a private window) downloads every day.
