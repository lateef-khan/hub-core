# Ordering

`ordering/` makes the draft Purchase Orders of a Supplier Group, on the group's order day. It extends
ERPNext's own reorder: the Item Reorder rows (typed by hand, or kept by the usage job in the reorder mode "From usage"; see [Usage](usage.md#usage)) are its order points and
quantities, and ERPNext's own Material Request code makes the drafts. It runs once a day (`scheduler_events`)
for every Supplier Group whose `next_order_date` is today or earlier. The **Make drafts now** button on a
saved Supplier Group runs the same function for that group in the background and shows a message when it
is done. A group that fails is rolled back and written to the Error Log, and the other groups still run.

**It refuses to run while Stock Settings' `auto_indent` (Auto Material Request) is on,** because ERPNext's
own reorder would order the same parts from the same rows, and each part would be ordered twice. The button
says so at once; on a day a group is due, the daily job writes the same message to the Error Log and does
nothing. It also needs
Buying Settings' `stock_warehouse`, and says so when it is empty. Turn `auto_indent` off in Stock Settings.

**The parts of a group** are the enabled stock Items whose default supplier (the Item Defaults table, for the
stock warehouse's company) is an enabled supplier whose Supplier Group is that group. Its order point and its
quantity are the `warehouse_reorder_level` and `warehouse_reorder_qty` of the Item's Item Reorder row (the
Purchase row inside the stock warehouse, lowest `idx` first, typed or written by the job: the ordering job reads
the row and does not care which), and its `warehouse` is where the order is for. A part without such a row has no shelf to order for and is left out. So is a retiring part
(Allow Purchase off) and a part whose End of Life is today or earlier: ERPNext refuses either on a Purchase
Order, and one such part in a group would otherwise roll back the whole group's drafts.

**The rule,** per part, with every Bin quantity added up over the stock warehouse and the warehouses under it:

| Quantity | Is |
| --- | --- |
| `available` | `actual_qty` - `reserved_qty` |
| `in_transit` | `ordered_qty` + `indented_qty` + the quantity on draft Purchase Orders that no Material Request line is behind (a draft line that came from a Material Request is already in `indented_qty`) |
| `backorder` | `reserved_qty`: customer orders not yet delivered |
| due | `available` + `in_transit` is below the order point |
| uncovered | `backorder` - (`actual_qty` + `in_transit`), and 0 when that is below 0 |
| quantity | the larger of the row's quantity (typed, or `cover_days` of usage) + `uncovered`, and the order point - (`available` + `in_transit`) (ERPNext's `max(qty, level - projected)`); then raised to the larger of the Item Supplier row's `min_order_qty` and the Item's `min_order_qty`, then up to a whole unit when the Item's stock UOM must be whole |

A backorder is ordered only when stock and what is on the way do not cover it, since it drives `available` +
`in_transit` below 0 and the order point is never below 0. So a backorder of 10 with nothing on hand, 70 on the
way and an order point of 60 orders nothing, and a part with no usage (order point 0, quantity 0) orders its
backorder. A backorder that stock covers adds nothing: 100 on hand, a backorder of 50, an order point of 60 and
a quantity of 60 order 60. A second run on the same day finds the first run's Material Request in `indented_qty` and orders
nothing. A draft or sent Purchase Order line that was typed by hand counts as on the way too.

When the order point is above the quantity (a long lead time and a short cover), the quantity is what it takes to
get back up to the order point, as in ERPNext's own reorder: an order point of 50, a quantity of 20 and 5 in stock
orders 45, not 20.

**Leaving parts out (the hook `hub_erp_order_exclusions`).** A company app can leave parts out of the drafts with a
rule of its own, without a change to Hub Core. It lists functions in its `hooks.py`, as dotted paths:

```python
hub_erp_order_exclusions = ["acme_custom.purchasing.leave_out.parts_to_leave_out"]
```

```python
from hub_erp.ordering.types.order_part import OrderPart


def parts_to_leave_out(parts: list[OrderPart]) -> list[str]:
	"""The item codes not to order in this run."""
```

For each run (one Supplier Group, from the daily job or **Make drafts now**), after the job has worked out which
parts are due and how much, it calls each function **once** with the whole list of due parts (`OrderPart`: item
code, supplier, warehouse, order point, quantity, minimum, whole-unit flag), not once per part. A rule that has to
look at many records can do it in one query for the batch, so it needs no cache. The function returns the item codes to
leave out (any iterable of strings, or nothing); a code that is not in the list is ignored, and the codes of several
functions add up. A part left out is not on the Material Request or the drafts of that run, is logged by the
`hub_erp` logger, and is due again on the next run. If every due part is left out, the run makes nothing and moves the
group's dates on without the "Draft Purchase Orders Ready" reminder. A function that raises stops the run for that group:
the error goes to the Error Log and no draft is made, so a broken rule never lets through a part it should have held
back. With no function listed, nothing is left out. The usage job and the Item Reorder rows are not touched.

**The drafts.** ERPNext's `create_material_request` (the function its own reorder uses) makes one submitted
Material Request of type Purchase for the company, with each line's Required By at today + the Item's
`lead_time_days`. Then each supplier's lines go to a draft Purchase Order. A supplier with an open draft that
was not sent yet (no "Sent to supplier on") gets the lines added to its newest one, through ERPNext's
`make_purchase_order` mapping; a sent draft is never changed. Every other supplier gets a new draft from
ERPNext's `make_purchase_orders_by_supplier`. Every draft that got lines has its `supplier_group` set to the
group of the run, since the "Draft Purchase Orders Ready" Notification links to the group's drafts by that field.

**A part the open draft already holds** (it was due again before the draft was sent, or **Make drafts now** ran
twice) is not added as a second row, because ERPNext refuses the same item twice in one Purchase Order when
Buying Settings' "Allow Item to be added multiple times in a transaction" is off (its default): "Same item cannot
be entered multiple times." The quantity is added to the row the draft has, in that row's UOM (the stock UOM quantity divided by the row's
conversion factor, up to a whole unit when that UOM cannot be split). The row keeps its warehouse and Required By.
The part is left out of the new Material Request. Where the row was made from a Material Request line, ERPNext
refuses to submit the Purchase Order for more than that line asks ("over limit"), and the Bin's `indented_qty`
would no longer match the draft. So the job raises that line by the same stock quantity: it saves the submitted request
with changed quantities, works out the Bin's `indented_qty`, the request's `per_ordered` and its status again, and
writes a comment on the request ("The ordering job raised the line of ... from ... to ... to match the draft
Purchase Order ..."). A row typed by hand has no line, so no request is touched. Only a row whose warehouse is
inside the stock warehouse grows, because the next run counts no other row as on the way. If the draft holds the
part only in a warehouse outside it, the part is skipped for that run and an Error Log names the part, the draft
and the row's warehouse. Parts the draft does not hold still get new rows, as before.

**After the drafts,** the group's `last_order_date` is set to today and the group is saved, which works out
`next_order_date` again and fires the Notification. A run that ordered nothing sets the two dates without
saving the group, so no reminder says that drafts are ready when none were made.

**Checking it on a site.** `ordering/__tests__/test_live.py` makes a Supplier Group, Items and draft Purchase Orders, runs
`make_group_drafts`, and sets "Allow Item to be added multiple times" off (the test site's setup wizard turns it on, which
hides the duplicate-item error). It is skipped where Frappe is not installed. On a test site: `bench --site erp set-config
allow_tests true`, then `bench --site erp run-tests --module hub_erp.ordering.__tests__.test_live`.
