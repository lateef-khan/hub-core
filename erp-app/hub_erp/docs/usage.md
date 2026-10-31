# Usage

`usage/` works out how fast each part is used, from ERPNext's own stock. It is modelled on Odoo 19's
`product.product.monthly_demand`, but counts in days, as ERPNext's lead time and its report "Itemwise Recommended
Reorder Level" do: it counts the stock that leaves the stock warehouse, and not a move
inside it, scrap, or a return. It runs once a day (`scheduler_events`), and the **Recompute usage** button
on Buying Settings runs the same function in the background (with the settings as saved) and shows a
message when it is done. It runs whether or not the site has stock movements yet: a part with none gets 0.
It needs `stock_warehouse`: while that is empty, the job writes nothing (no usage, no reorder row) and
logs that the setting is not set, and the button refuses with a message to set it first.

For each enabled stock Item that is not past its End of Life, it adds up the **outflows** of the last `usage_days` days (the "Usage Window
(Days)" setting, a rolling window that ends today, today
included, so both ends count as in ERPNext's report) in one grouped query over the Stock Ledger Entry. A row counts when it is not cancelled, has
`actual_qty` below 0, and sits in the `stock_warehouse` or a warehouse under it, and is:

- a Delivery Note, a Sales Invoice that updates stock, or a POS Invoice row; or
- a Stock Entry row whose Stock Entry Type is in `usage_stock_entry_types`. A row whose Stock Entry moves
  the stock to a warehouse inside the stock warehouse is a move between shelves and never counts. So a
  Material Transfer counts only when its type is in the setting and it goes to a warehouse outside.

A Stock Reconciliation, a purchase return and a cancelled row never count. A customer's return is not
taken off the total.

The job writes up to two things, and only on an Item whose values change (its `modified` stays as it was).
The first it always writes. The second depends on the **Reorder Mode** setting (see below):

- **Read-only fields** in the "Usage" section of Item:

| Item field | Is |
| --- | --- |
| `daily_usage` (label "Daily Usage") | the total outflow ÷ `usage_days`: the report's "Avg Daily Outgoing" |
| `usage_from` | the day of the first counted outflow in the window; empty with none |
| `usage_updated_on` | when the job last changed these values |

- **One Item Reorder row** per enabled stock Item that can still be bought (Allow Purchase on; see [Retiring a part](retiring-a-part.md#retiring-a-part); reorder mode "From usage" only), in ERPNext's own Auto re-order table
  (`reorder_levels`). ERPNext's reorder rule reads it. The row has `warehouse_group` = the stock
  warehouse, `material_request_type` = Purchase, and `warehouse` = the Item's default warehouse for the
  stock warehouse's company (the Item Defaults table), or else Stock Settings' default warehouse. The
  warehouse must be a shelf (not a group, not disabled) inside the stock warehouse; an Item with none gets
  no row. The row's numbers are:

| Row field | Is |
| --- | --- |
| `warehouse_reorder_level` | `daily_usage` × (`lead_time_days`, when `add_lead_time_demand` is on, + `safety_days`) + the Item's `safety_stock` |
| `warehouse_reorder_qty` | `daily_usage` × `cover_days`; the level when that is 0 and the level is above 0 (ERPNext's Item `validate` refuses a level with no quantity) |

With Safety Days 0 and Add Lead Time Demand on, the level is exactly ERPNext's own: the report's average daily
outgoing × lead time + safety stock, which is also what the Item's help text says. Safety Days is the one setting
added: a buffer in days of usage, so it grows with the usage, while the Item's Safety Stock is a fixed quantity.
Min Order Qty is not in the row: the ordering job raises each order to it (see [Ordering](ordering.md#ordering)), and the row stays pure
usage. A worked example, today 2026-10-27, 120 units out in the window, lead time 14 days:

| Settings (window / cover / safety, lead time) | Safety Stock | Daily usage | Level | Quantity |
| --- | --- | --- | --- | --- |
| 183 / 183 / 183, lead time off | 0 | 0.6557 | 120 | 120 |
| 183 / 183 / 183, lead time off | 10 | 0.6557 | 130 | 120 |
| 180 / 30 / 0, lead time on (the defaults) | 10 | 0.6667 | 19.33 | 20 |

Every Item Reorder row with Purchase as `material_request_type` and a `warehouse` inside the stock
warehouse belongs to the job. The job keeps one such row per Item, on the Item's shelf: it writes the
shelf, `warehouse_group` and the numbers into the row with the lowest `idx`, in place, deletes the other
such rows, and makes one when there is none. So a change of the Item's shelf, of Stock Settings' default
warehouse, or of the stock warehouse setting moves the row with it, and a duplicated Item gets its own
numbers in its copied row. An Item with no shelf keeps its rows as they are. The job never touches a row of
another request type, or for a warehouse outside the stock warehouse: a person who wants their own numbers
uses one of those. It writes the rows straight to the database, not by saving the Item. A row of 0 and 0
is normal in the first months: ERPNext's reorder skips it, and it fills in as history builds up.

**Reorder Mode** (`reorder_mode`, Buying Settings > Purchasing, next to the window) says who sets the Item
Reorder level and quantity. The usage numbers above are worked out in both modes.

| Mode | The usage job | The Item Reorder rows |
| --- | --- | --- |
| Typed by hand (the default: a new site changes nothing) | writes `daily_usage` only; it does not read, write, move or delete any Item Reorder row | typed by hand in the Item's Auto re-order table, as in plain ERPNext; ERPNext's own reorder and the ordering job read them |
| From usage | writes `daily_usage` and the Item Reorder row as above | the level and quantity above |

Switching the mode deletes nothing. When the mode becomes "Typed by hand", a row the job wrote earlier stays
in the Item's table as an ordinary Item Reorder row, with the numbers of its last run, which no later run
changes. The user edits or deletes it like a row of their own, and ERPNext's reorder and the ordering job
read it as it is. A row of 0 and 0 does nothing. When the mode becomes "From usage" again, the job takes the
first Purchase row inside the stock warehouse of each stock Item as its own again, as above, and removes the
other such rows; so Buying Settings warns on that save, and a row typed by hand that must stay uses another
request type or a warehouse outside the stock warehouse. For the ordering job to see a typed row it needs
request type Purchase and a warehouse inside the stock warehouse.

In the reorder mode "From usage", an Item with Allow Purchase off still gets its usage, but the job deletes
the rows it owns for it, so no reorder rule picks the part. An Item whose End of Life is today or earlier is
left alone in both modes: nothing is written to it, and its rows stay as they are. In the mode "ERPNext
default" the job never touches a row, so a retiring part keeps the rows the user typed; the ordering job
still leaves it out.

The lead time stays ERPNext's own `lead_time_days`, and `safety_stock` is read, not changed. Stock Settings'
`auto_indent` (ERPNext's automatic reorder) is left as the site has it: the job only fills the rows in.
