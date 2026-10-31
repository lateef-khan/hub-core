# Ship queue

The ship queue is ERPNext's own Sales Order list, with a stage on each submitted order. People ship only orders whose
stock is **reserved** (ERPNext's Stock Reservation, Stock Settings > Stock Reservation), because reserved stock is held
for that order: no other order and no Pick List can take it. So a pick sheet printed from the Ready stage has its
stock. `apply_shipping` runs on every install and migrate of a site with ERPNext.

**The stages** (`shipping/stage.py`). Nobody sets a stage by hand; the hooks work it out again whenever what it reads
changes (`shipping/orders.py`). First match wins:

| Stage | Rule |
| --- | --- |
| (none) | Not submitted, Closed or Cancelled, or nothing left to ship (only non-stock lines) |
| On hold | ERPNext's own status On Hold: a person uses Status > Hold, and Status > Resume |
| Shipped | Every line delivered (`per_delivered` 100) |
| Picking | A draft Delivery Note has a line of the order |
| Ready | Every stock line still to ship is reserved (`stock_reserved_qty`). With "Allow part shipments", one reserved line is enough |
| Back ordered | The rest |

A person's other call is **Ship Priority** (`ship_priority`, a check that can change after submit): the order goes first
in its stage. In every stage the queue lists Ship Priority orders, then the oldest Delivery Date.

The stage is a stored, read-only field (`ship_stage`), because a list cannot filter for it: a filter on a child table
matches when *any* line matches, never when *every* line is reserved, and a draft Delivery Note is another DocType.
The sort key is the hidden `ship_queue_order`, since a list sorts by one field.

**The tabs.** Five list layouts of Sales Order for everyone, in the list's layout menu: "Ship queue: Ready",
"Ship queue: Back ordered", "Ship queue: Picking", "Ship queue: On hold" (each in queue order), and
"Ship queue: Shipped (7 days)". Shipped counts its 7 days from the order's last ship date (`last_shipped_on`, read
only): the posting date of its latest submitted Delivery Note, kept up to date with the stage. It does not count from
`modified`, so an edit or an invoice on an old order does not bring it back. The tabs are made once (site default
`hub_erp_ship_queue_layouts_made`), so a layout staff change or delete stays as they left it. The Ship Stage filter in the list's filter bar does the same for any stage.

**Print pick sheets** (packer). In "Ship queue: Ready", tick the orders, then Actions > Print pick sheets. For each
order still in Ready it makes one draft Delivery Note of its reserved stock, with ERPNext's own
`make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse (bin) its stock is reserved in. Then
"Open the PDF" prints them all in the **Pick Sheet** format: the order, the customer, and the lines bin by bin with a
box to tick, no prices. The orders move to Picking. Pick and pack, then open each draft Delivery Note, add the
tracking number and submit it: the order moves to Shipped, and ERPNext uses up the reservation.
ERPNext 16 refuses a Pick List for an order that has reserved stock (`create_pick_list` and the Pick List's
`before_submit`), so the pick sheet is the draft Delivery Note. The Pick Sheet format is made once (site default
`hub_erp_pick_sheet_made`).

**Reserve stock** (after a restock). Stock that arrives on a Purchase Receipt not made for a Sales Order reserves
nothing by itself. In "Ship queue: Back ordered", tick the orders, then Actions > Reserve stock. It runs ERPNext's own
Sales Order reserve on each order still in Back ordered, one at a time in queue order, so the first orders get the
stock first. The orders that are now fully reserved move to Ready. With "Allow part shipments", a partly reserved
order is already in Ready: tick it there too, and Reserve stock tops up its missing lines in the same queue order.
It needs the rights of ERPNext's Stock Reservation > Reserve (write on each Sales Order, create on Stock Reservation
Entry); an order you may not change is skipped with "no permission for this order". An order with a line ERPNext
will not reserve (its Reserve Stock box off, or a group warehouse) stays Back ordered, and with "Fill whole orders
first" Reserve stock skips it with "a line cannot be reserved". Both actions lock each order while they work on it,
so two people running them at once cannot pick or reserve one order twice.

**Two choices in Stock Settings**, right after "Auto Reserve Stock" (`shipping/settings.py`):

- **Ship Queue: Partly Reserved Orders**: "Ship whole orders only" (the default) or "Allow part shipments". With part
  shipments, a partly reserved order is Ready too, and its pick sheet carries only what is reserved. Changing it
  works out the stage of every open order again, in the background.
- **Ship Queue: Reserve Stock After a Restock**: "Fill whole orders first" (the default) skips an order whose missing
  lines the free stock cannot fully cover, so stock is not spread over orders that still cannot ship. "Spread in
  queue order" lets each order in turn take what it can, and an order that got nothing is skipped with "no free
  stock" or "a line cannot be reserved" (ERPNext's own "Allow Partial Reservation" still applies).

ERPNext reserves stock only in the warehouse of the order's line, never in a group warehouse. Keep each part's stock
in the warehouse its Sales Order lines use (the Item's default warehouse), or nothing gets reserved and every order
stays Back ordered.
