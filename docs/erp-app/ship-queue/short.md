# Ship queue: the Short button

**The Short button** (`shipping/short.py`, `public/js/delivery_note_short.js`). A part runs out halfway through a pick
sheet: the system says the bin has it, the shelf does not. Without a step for it, the order's reservation stays on stock
that is not there, and the ERP refuses to recount the bin (a Stock Reconciliation is refused while any stock of its
items is reserved) until someone unreserves. So each stock line of a draft pick sheet has a **Short** button (the
Short column of the Items table). It asks in one dialog how many are missing (the default is the quantity not scanned
yet) and says what happens. Then, in one request and one transaction, it:

1. **Unreserves the line**, with the ERP's `cancel_stock_reservation_entries`. The ERP unreserves a whole Stock
   Reservation Entry, never part of one, so the line's whole hold goes, the scanned units too. Only that line is asked
   for, so the order's other lines keep their reservation. With *Allow part shipments* the units the note keeps are
   reserved again (step 3).
2. **Makes and submits a Stock Entry** (Material Issue) of the missing units, from the line's warehouse, with a remark
   that names the Delivery Note and the Sales Order. The stock count is right at once, so nothing (Reserve stock, the
   Automatic reserve, or the ERP's reserve on a Sales Order) can reserve the missing units again. It comes after
   the unreserve, because the ERP refuses stock going out below the reserved stock. The expense account and cost
   centre are the company's Stock Adjustment Account and default cost centre. The ERP refuses the submit for a part
   with a batch or serial number, so such a part is refused and nothing changes. The Sales Order gets a comment that
   names the part, the note and the Stock Entry. If the part was only misplaced, a stock count puts it back later.
3. **Follows Stock Settings > Ship Queue: Partly Reserved Orders**:
   - *Ship whole orders only*: the draft Delivery Note is deleted, the parts go back to their bins, and the order goes
     back to **Back ordered** (its short line is no longer reserved).
   - *Allow part shipments*: the note keeps what is scanned. The line goes down by the missing quantity, and a line
     with nothing left leaves the note. What the line keeps (scanned, or still to scan when fewer are marked short
     than are not scanned) is reserved again for the order's line with the ERP's reserve, so no other order can
     take it before the note ships. The packer scans the rest and submits as usual. The order's remainder is
     **Back ordered**, as soon as the note ships. A note left with no stock line is deleted. A line in a pack UOM
     must keep a whole number of packs: a short that leaves part of one (5 short on 2 Box of 12, 12 scanned) is
     refused and nothing changes. Short a whole pack, or change the line to the stock UOM first.
4. **Works the order's stage out again** with the ship queue's rule (`shipping/stage.py`). There is no stage of
   its own for a short order.

When stock comes in, the **Automatic reserve** (below) reserves the order's missing line again. The button needs the
rights the ERP asks for each step: change the note (and delete it when it is deleted), cancel on Stock Reservation
Entry, create and submit on Stock Entry, and create and submit on Stock Reservation Entry (with *Allow part
shipments*, for the units the note keeps). The Stock Entry is submitted as the user, not as the system, so a user
without the submit right on Stock Entry is refused. The ERP checks each right, and a refusal rolls the whole request
back, so nothing changes. A fully scanned line has nothing short, so it is refused, and so
is a quantity above what is not scanned. The Short button is on the Delivery Note only: an order with reserved stock
cannot have a Pick List, so there is no reservation to unreserve there.
