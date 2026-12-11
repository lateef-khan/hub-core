# Ship queue: tabs and pick sheets

**The tabs.** The tabs of the point "Ship queue": six list layouts of Sales Order for everyone, in the list's layout
menu: "Ship queue: Awaiting payment", "Ship queue: Back ordered", "Ship queue: On hold", "Ship queue: Picking",
"Ship queue: Ready" (each in queue order), and "Ship queue: Shipped (7 days)". A Pickup point also has "Ready for pickup",
and "Collected (7 days)" in place of Shipped (see [Fulfillment points](../fulfillment-points.md)). Each
filters on the point and the stage of the order's lines. Shipped and Collected count their 7 days from the last ship date of the point's lines (`fulfillment_shipped_on`, read
only): the posting date of the latest submitted Delivery Note with one of them, kept up to date with the stage. It does
not count from `modified`, so an edit or an invoice on an old order does not bring it back. The point makes its tabs
when it is saved: rename, order or hide them on the Fulfillment Point (see [Fulfillment points](../fulfillment-points.md)).
A tab staff change in Desk stays as they left it. The Ship Stage filter in the list's filter bar does the same for any
stage of the whole order.

**Print pick sheets** (packer). In "Ship queue: Ready", tick the orders, then Actions > Print pick sheets. A company app may
ask a question first, such as who picked the orders (see [Ask first](../company-hooks.md#ask-first)). For each
order still in Ready it makes one draft Delivery Note of its reserved stock on the tab's point, with the ERP's
`make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse (bin) its stock is reserved in. The note
lists its lines in bin order (by warehouse name; a line with no warehouse, such as a service, last), so the picker
walks the bins in order. Then
"Open the PDF" prints them all as one PDF in the **Delivery Note's default print format** (the framework's standard format
when the site has set none). Hub Core has no print format of its own for this: a company that wants another layout
sets its default print format on Delivery Note. The PDF is made with Print Settings > PDF Generator, which
Hub Core sets to Chrome once (see [Site defaults](../site-defaults.md)). The orders move to Picking. Pick and pack,
scan the parts and the tracking (below): the note submits by itself, the order moves to Shipped, and the ERP uses up
the reservation.
**Print again.** Tick an order in Picking (with orders in Ready or alone) and press Print pick sheets: its open pick
sheet goes into the same PDF, in queue order, as it is. Nothing is made or changed: no new note, the same stage, the
same stock and reservations. The message names the orders that got a new sheet and those printed again. An order in
Picking with no open draft note, or more than one, is skipped with that reason. Orders in later stages (Ready for
pickup, With partner, Shipped) are skipped as before.
The ERP version 16 refuses a Pick List for an order that has reserved stock (`create_pick_list` and the Pick List's
`before_submit`), so the pick sheet is the draft Delivery Note.
A pick sheet has the order's number, so its form and the Delivery Note list call it **Pick sheet**, not "Draft"
(`public/js/delivery_note_list.js`). Any other draft note still says Draft.

**A note made by hand.** An order in Ready or Picking ships through its pick sheet, which carries the queue's checks.
A plain draft made from the order (the ERP's Create > Delivery Note, the claim order's **Ship items**, a note's Get Items
From > Sales Order) would skip them and put the order in Picking, where no scan opens it. So, while Stock Reservation is
on, the server refuses such a note for an order in Ready or Picking, and says what to do instead: in Ready, tick it and
print its pick sheet; in Picking, the open pick sheet's number (`shipping/manual_note.py`, which stands in for the ERP's
`make_delivery_note`). The claim order's Ship items is hidden then. An order in any other stage gets its note by hand as
before. Hub Core's own steps (Print pick sheets, a partner send,
the shipped step) make their notes as before, so an order still ships in more than one note: a part shipment, a second
fulfillment point, a later shipment. With Stock Reservation off no order reaches Ready, so a note by hand is allowed. The
ERP's own bulk action in the Sales Order list, Actions > Delivery Note, calls the mapper directly and is not checked.

**Hand over** (a Pickup point). The buyer collects a Pickup point's order, so its stock leaves when the buyer takes the
goods, not when the sheet is packed. Its pick sheet is a draft Delivery Note marked **Waits For Hand Over**
(`ship_queue_hand_over`). The packer scans its parts as on any pick sheet, but the finish never submits it and no
tracking is asked: when the last part is scanned the work is **Ready for pickup**, and the packer is told it is packed.
When the buyer collects the goods, someone presses **Hand over**: the button on the note, or Actions > Hand over in the
Sales Order list on the ticked orders of "<point>: Ready for pickup" (each work in that stage; others are left and named).
It submits the work's Delivery Note, which is when the ERP uses up the reservation, and the work is **Collected**. The ERP's
checks stay the gate: a note of an unpaid order is refused (`payment_hold.py`), and the order is left as it was.
A Pickup point whose scan step is off has no scan to say a sheet is packed, so its work stays in Picking until Hand
over. A Pick List for a Pickup point finishes by making the note and leaving it unsubmitted, marked as fully scanned
(its parts were scanned into the list), so it is Ready for pickup at once.
