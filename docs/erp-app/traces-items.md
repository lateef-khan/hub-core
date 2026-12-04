# The Items card of the Traces page

Under the runs chart of [the Traces page](traces-page.md), the Items card shows one operation's items a day (a week,
past 92 days), stacked by the values of one field. An operation is a root span's `code.function.name`: for a job run, the job's method; for an API call, the method called. An item is any span with a
parent ([Traces](traces.md#recording-items)). The card is `components/ItemsCard.vue` in
`frontend/src/pages/traces/`.

## Nothing is set up first

Hub Core names no operation and no field. The page finds them in the loaded day files (`lib/duck.js`):

- The operations that have items in the range. The card shows only when there is one.
- For the one operation in the Operation filter: each item name and its count, and each key of the items' `attributes`, per item
  name, with how many items have it, how many values it has, and its 3 most common values (`itemFields`).

A company names its keys, lets them through its allow-list ([Traces](traces.md#the-allow-list)), and the field
picker lists them on the next load.

## What it shows

- **Pick one operation.** With none or more than one in the Operation filter, the card lists the operations that have items,
  as buttons. One with no items in the range points at how to record them.
- **The field picker.** Two fields are always there: Result (OK or Failed, from the item's status) and, when the operation
  writes 2 or more kinds of item, Item name. Then the found keys, grouped by item name. A key read on one item name counts
  only that kind of item.
- **The chart.** Items a day by the field's value, on the item's own UTC day. The 8 values with the most items get a
  color, then Other (the rest of the values) in the palette's red, and (no value) in grey (`COLORED` in
  `lib/breakdown.js`). Result has no Other, so its Failed takes that red. Count shows the
  number of items; Share % turns each bar to 100%. The chart's own legend hides a value.
- **The legend table.** Each value with its label (the raw value under it), its items and its share, then all items and
  a day average. A click on a value keeps, in the run table and the numbers above it, the runs that have such an item
  (`itemMatch` in `whereOf`); the card itself keeps every value. A tag above the run table clears it.
- A field with more than 8 values says how many values and items went to Other.
- A view whose field the operation's items do not have in the range lists the fields they have.

The card counts the items of the runs the filters keep: the date range, Result, Error type, Started by and Service also
narrow the items.

## Views

A view keeps a name, the operation, the item name, the field, and a label and color for any value (a value with no label
shows as it is). It keeps no date range and no other filter. The Views menu, next to Refresh, opens a view (it sets the
Operation filter to its operation and the field), renames it or deletes it. Save view on the card saves what is on screen; with a view open, it
saves changes or saves a new one. The page opens the last view left open again next time.

Views are kept in this browser, per site and user, under `hub_erp.traces.views.<site>.<user>`. `lib/views.js` is the
only code that knows where: the page calls its `list`, `load`, `save`, `remove`, `lastOpen` and `rememberOpen`, all
async. A store on the server (a DocType for shared views) can take its place with the same 6 calls, and no other change.
What is kept is read as outside data: an entry that is not a view is dropped. When the browser will not keep a view
(storage full or turned off), the save dialog says so.
