# Ship queue

The ship queue is ERPNext's own Sales Order list, with a stage on each submitted order. People ship only orders whose
stock is **reserved** (ERPNext's Stock Reservation, Stock Settings > Stock Reservation), because reserved stock is held
for that order: no other order can take it, and a Pick List that picks it makes the Delivery Note fail. So a pick
sheet printed from the Ready stage has its stock. `apply_shipping` runs on every install and migrate of a site with ERPNext.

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
"Open the PDF" prints them all as one PDF in the **Delivery Note's default print format** (Frappe's standard format
when the site has set none). Hub Core has no print format of its own for this: a company that wants another layout
sets its own default print format on Delivery Note. The orders move to Picking. Pick and pack, scan the parts (below),
then open each draft Delivery Note, add the tracking number and submit it: the order moves to Shipped, and ERPNext
uses up the reservation.
ERPNext 16 refuses a Pick List for an order that has reserved stock (`create_pick_list` and the Pick List's
`before_submit`), so the pick sheet is the draft Delivery Note.

**The part scan check.** Each draft Delivery Note that "Print pick sheets" makes is marked (`ship_queue_scan`), and
only those notes have the check; a Delivery Note made any other way is left as ERPNext has it. On a marked draft
(`shipping/scan.py`, `public/js/delivery_note_scan.js`):

- The packer scans each part's package into the **Scan Part** box, with a keyboard-style USB or Bluetooth scanner or
  the phone camera. A package's barcode is its part number, an Item Barcode equal to the item code (see
  [Barcodes](barcodes.md)). When a package has no barcode, typing the part number into the same box and pressing Enter
  counts as a scan and is checked the same way.
- One scan counts one package and adds it to the line's **Scanned Qty (Stock UOM)**, with ERPNext's own barcode
  scanner (`erpnext.utils.BarcodeScanner`). With no UOM on the Item Barcode, a package is one unit. A carton barcode
  (an Item Barcode with the carton's UOM) counts one pack: what is in the carton, from the Item's UOM conversion.
  The line's quantity is compared in stock units (`stock_qty`, "Qty as per Stock UOM"), so a pack scan counts
  right whatever UOM the line is in.
- **Prompt Qty** (a switch on the draft, as Pick List has): after a scan, ask how many packages instead of counting
  one. The count is still capped at what is left on the line. There is no rule to scan every unit one by one.
- A part that is not on the note is refused ("X is not on this Delivery Note."), and so is one more of a part that is
  fully scanned ("All X are scanned already."), and a pack or a count that is more than what is left on the line. A
  scan never adds a line.
- It checks the part and the quantity only. There is no bin check: a bin label is refused ("Scan a part, not a bin."),
  and each line keeps the bin its stock is reserved in.
- ERPNext's own Scan Barcode box is hidden on a marked draft, because it adds a line for any part.
- **Submit is refused** until every stock line has its whole quantity scanned. The message lists each line that is
  short. A line of a part that is not stock (a service) needs no scan.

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
