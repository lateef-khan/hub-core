# Ship queue

The ship queue is the ERP's Sales Order list, with a stage on each submitted order. People ship only orders whose
stock is **reserved** (the ERP's Stock Reservation, Stock Settings > Stock Reservation), because reserved stock is held
for that order: no other order can take it, and a Pick List that picks it makes the Delivery Note fail. So a pick
sheet printed from the Ready stage has its stock. `apply_shipping` runs on every install and migrate of an ERP site.

**Fulfillment points.** Each line of a Sales Order goes to a fulfillment point, and each point has its own tabs (see
[Fulfillment points](fulfillment-points.md)). The stage below is worked out for each point's lines of the order; a
Partner point shows **With partner** where this table says Ready or Picking, and a Pickup point shows **Ready for
pickup** for a packed pick sheet where this table says Picking, and **Collected** where it says Shipped (see **Hand
over** below). Every site has the point "Ship queue", and an order whose lines are all on one point is staged exactly as
this page says.

**The stages** (`shipping/stage.py`). Nobody sets a stage by hand; the hooks work it out again whenever what it reads
changes (`shipping/orders.py`). First match wins:

| Stage | Rule |
| --- | --- |
| (none) | Not submitted, Closed or Cancelled, or nothing left to ship (only non-stock lines) |
| On hold | the ERP's status On Hold: a person uses Status > Hold, and Status > Resume |
| Shipped | Every line delivered (`per_delivered` 100) |
| Awaiting payment | The customer must pay first and has not paid yet (see **Awaiting payment** below) |
| Picking | A draft Delivery Note has a line of the order |
| Ready | Every stock line still to ship is reserved (`stock_reserved_qty`). With "Allow part shipments", one reserved line is enough |
| Back ordered | The rest |

A person's other call is **Ship Priority** (`ship_priority`, a check that can change after submit): the order goes first
in its stage. In every stage the queue lists Ship Priority orders, then the oldest Delivery Date.

The stage is a stored, read-only field (`ship_stage`), because a list cannot filter for it: a filter on a child table
matches when *any* line matches, never when *every* line is reserved, and a draft Delivery Note is another DocType.
The sort key is the hidden `ship_queue_order`, since a list sorts by one field.

**Awaiting payment.** An order the customer must pay first does not reach Ready or Back ordered until it is paid, so it
cannot be picked or shipped by mistake. The amount due is the order's Rounded Total, or its Grand Total when rounding is
off. An order needs **no** payment first when that amount is 0 (all warranty) or it has a **Payment Terms Template** (a
credit-terms customer ships first and pays the invoice). Any other order is paid when the ERP's **Advance Payment
Status** is Fully Paid, **or** its **Advance Paid** covers the amount due, **or** its submitted Sales Invoices (returns
left out) cover the amount due and have nothing outstanding. It stays in Awaiting payment while it is unpaid or part
paid. These ways to pay release it:

- The pay link: **Create > Payment Request** on the Sales Order. When the customer pays, the ERP records the payment and
  the order's Advance Payment Status becomes Fully Paid.
- A card taken by phone: enter it as a **Payment Entry** against the order (Create > Payment). The ERP adds it to Advance
  Paid and leaves Advance Payment Status as it was, which is why Advance Paid counts too.
- A payment taken on the order's **Sales Invoice** (a Payment Entry or a Payment Request against the invoice), once the
  invoices are paid in full.

The stage is worked out again when a Payment Request or a Payment Entry (against the order or its invoice) or a Sales
Invoice of the order is saved, submitted or cancelled
(`shipping/orders.py`), so the order moves on by itself, to Ready or Back ordered, with no button. A cancelled
payment puts it back. An order already On hold or Shipped keeps that stage. There is no setting for this and no
new button: the rule is `awaiting_payment` in `shipping/stage.py`. While the order is unpaid, a Delivery Note for it
cannot be saved or submitted, however it was made (Print pick sheets, Ship items, or the ERP's Create > Delivery Note),
and neither can a Sales Invoice for it with **Update Stock** ticked, which ships the stock too: the `validate` hook
(`shipping/payment_hold.py`) refuses it with "The customer must pay before ... ships". A return is not held, and an
invoice without Update Stock ships nothing, so it is not held either. The Warranty Claim order's **Ship items** button is hidden while the order is Awaiting payment.
"Print pick sheets" never makes a pick sheet for an order in Awaiting payment, and "Reserve stock" and the automatic reserve skip it, as they skip any order
that is not Back ordered. Once it is paid and in Back ordered, use Reserve stock as before.

**The tabs.** The tabs of the point "Ship queue": six list layouts of Sales Order for everyone, in the list's layout
menu: "Ship queue: Awaiting payment", "Ship queue: Back ordered", "Ship queue: On hold", "Ship queue: Picking",
"Ship queue: Ready" (each in queue order), and "Ship queue: Shipped (7 days)". A Pickup point also has "Ready for pickup",
and "Collected (7 days)" in place of Shipped (see [Fulfillment points](fulfillment-points.md)). Each
filters on the point and the stage of the order's lines. Shipped and Collected count their 7 days from the last ship date of the point's lines (`fulfillment_shipped_on`, read
only): the posting date of the latest submitted Delivery Note with one of them, kept up to date with the stage. It does
not count from `modified`, so an edit or an invoice on an old order does not bring it back. The point makes its tabs
when it is saved: rename, order or hide them on the Fulfillment Point (see [Fulfillment points](fulfillment-points.md)).
A tab staff change in Desk stays as they left it. The Ship Stage filter in the list's filter bar does the same for any
stage of the whole order.

**Print pick sheets** (packer). In "Ship queue: Ready", tick the orders, then Actions > Print pick sheets. A company app may
ask a question first, such as who picked the orders (see [Ask first](company-hooks.md#ask-first)). For each
order still in Ready it makes one draft Delivery Note of its reserved stock on the tab's point, with the ERP's
`make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse (bin) its stock is reserved in. The note
lists its lines in bin order (by warehouse name; a line with no warehouse, such as a service, last), so the picker
walks the bins in order. Then
"Open the PDF" prints them all as one PDF in the **Delivery Note's default print format** (the framework's standard format
when the site has set none). Hub Core has no print format of its own for this: a company that wants another layout
sets its default print format on Delivery Note. The PDF is made with Print Settings > PDF Generator, which
Hub Core sets to Chrome once (see [Site defaults](site-defaults.md)). The orders move to Picking. Pick and pack,
scan the parts and the tracking (below): the note submits by itself, the order moves to Shipped, and the ERP uses up
the reservation.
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

**The part scan check.** The scan is written once (`public/js/part_scan.js`, server side `shipping/scan.py`) and
works on two documents, through one small "plug" each: the values that say where the scan counts.

| | Delivery Note (Hub Core's pick sheet) | Pick List (the ERP's) |
| --- | --- | --- |
| Scanned when | a draft that "Print pick sheets" marked (`ship_queue_scan`) | a draft for Purpose Delivery with the ERP's **Scan Mode** on |
| Lines | Items | Item Locations |
| A scan counts into | Hub Core's **Scanned Qty (Stock UOM)** | The ERP's **Picked Qty (in Stock UOM)** |
| Up to | Qty in Stock UOM | Qty (in Stock UOM) |
| Prompt Qty | Hub Core's switch on the note | the ERP's Prompt Qty |
| Scan box | Hub Core's **Scan Part** | Hub Core's **Scan Part** |
| Submit refused until all is scanned | Hub Core's check (`check_scanned`) | the ERP's Scan Mode check |
| Finish | Submit the note (a Pickup point's note waits for Hand over) | Submit the list, make the note, put the tracking on it, submit it (**The Pick List finish**) |
| Plug | `public/js/delivery_note_scan.js` | `public/js/pick_list_scan.js` |

A Delivery Note made any other way, and a Pick List for another purpose or with Scan Mode off, is left as the ERP has
it. On a document in the flow:

- The packer scans each part's package into the **Scan Part** box, with a keyboard-style USB or Bluetooth scanner or
  the phone camera. A package's barcode is its part number, an Item Barcode equal to the item code (see
  [Barcodes](barcodes.md)). When a package has no barcode, typing the part number into the same box and pressing Enter
  counts as a scan and is checked the same way.
- One scan counts one package and adds it to the line's **Scanned Qty (Stock UOM)**, with the ERP's barcode
  scanner (`erpnext.utils.BarcodeScanner`). With no UOM on the Item Barcode, a package is one unit. A carton barcode
  (an Item Barcode with the carton's UOM) counts one pack: what is in the carton, from the Item's UOM conversion.
  The line's quantity is compared in stock units (`stock_qty`, "Qty as per Stock UOM"), so a pack scan counts
  right whatever UOM the line is in.
- **Prompt Qty**: after a scan, ask how many packages instead of counting one. The count is capped at what is
  left on the line. There is no rule to scan every unit one by one.
- A part not on the document is refused ("X is not on this Delivery Note.", "X is not on this Pick List."),
  and so is one more of a fully scanned part ("All X are scanned already."), and a pack or a count that is
  more than what is left on the line. A scan never adds a line.
- It checks the part and the quantity only. There is no bin check: a bin label is refused ("Scan a part, not a bin."),
  and each line keeps the bin its stock is reserved in.
- The ERP's Scan Barcode box is hidden, because it adds a line for any part, and two boxes would count each scan
  twice.
- **Submit is refused** until every stock line has its whole quantity scanned. On a Delivery Note the message lists
  each line that is short, and a line of a non-stock part (a service) needs no scan. On a Pick List the ERP's
  Scan Mode check refuses it.
- On a Pick List, the first scan turns the ERP's **Pick Manually** on. With it off, the ERP finds the bins again on
  every save and drops each line not yet picked, so a save in the middle of a pick could move the lines still to
  scan. The ERP's scan box caps a line at its Qty in the line's UOM (a line of 2 Box of 10 stops after 2 scans,
  while Scan Mode wants 20); Hub Core's box caps it at the Qty in Stock UOM.

**Save each scan.** Each accepted scan is written at once (`save_scan` in `shipping/scan.py`), so a tab that closes
loses nothing. It is a light write of that one line's count, not a save of the form: a fast scanner does not stall the
form, and the note's `modified` stays, so the open form can be saved. The writes go one after the other in the
order scanned. The server keeps the scan rules, whatever the browser sends: the line is on this sheet, the sheet is
still an open draft in the flow, the count never goes past the line's Qty in Stock UOM, and the user may write the
document (otherwise the scan is refused and the line goes back to the count it had). A scan the form refuses itself
(a part not on the sheet) is never sent. A Pick List not saved yet, or whose Scan Mode or Purpose was changed
and not saved, keeps its counts in the form until it is saved, as the ERP's scan does: the server does not have it
in the flow yet. The count is the same on a Delivery Note and a Pick List. On a Pick List
The ERP's Scan Mode check stays the gate on submit; on a Delivery Note `check_scanned` does.

**Tracking and finish** (Delivery Note, `public/js/pack_finish.js`). The zero-click loop: scan the sheet, scan the
parts, scan the carrier label's tracking barcode, and the note submits and the cursor is free for the next sheet. The
only click is **Finish without tracking**, for an order with no carrier that has no code to scan.

- **Scan Tracking** (under Scan Part) takes the label's tracking barcode and puts it on the ERP's **Transport
  Receipt No** (`lr_no`). It is written at once, and it cannot change after the note is submitted, which is why
  the note waits for it: a site's tracking email (a Notification on Submit) reads Transport Receipt No and Transporter. The
  **Transporter** (the ERP's field, in Transporter Info) shows under the box; the packer or the site's setup
  chooses it. The box refuses an obvious mis-scan with a red message and writes nothing: this note's number, a
  part (an Item Barcode or a part number), and a value longer than the field's 140 characters. Another open pick
  sheet's number opens that sheet, as in Scan Part, so the packer can stop before the label and go on.
- **No tracking** is for an order with no carrier (customer pickup, your own van). It needs no number. Scan the **No
  tracking code** into Scan Tracking *or* Scan Part, any time, or press **Finish without tracking** on the form. The
  code is one fixed text, `NO-TRACKING` (`NO_TRACKING_CODE` in `shipping/scan.py`), so a site's print format prints
  it as a barcode, like the sheet's number: for example `<svg data-barcode-value="NO-TRACKING"></svg>` in the
  Delivery Note's print format. Hub Core prints nothing itself. The browser remembers "no tracking" only until the
  note is closed (it is not written on the note); scanning the code again after a reopen is one scan.
- **Auto finish.** The note submits by itself when **both** are done, in any order: every stock line is scanned in
  full (a service line needs no scan), and tracking is in (a Transport Receipt No on the note) or "No tracking" was
  given. It runs after each accepted part scan and each tracking or No tracking scan. It does not ask "Permanently
  Submit?". The server stays the gate: `check_scanned` refuses a submit with a part not scanned. Then the packer
  sees "Done. Scan the next sheet." and scans the next sheet's number, anywhere in the Desk (below).
- **The cursor.** A sheet opens with the cursor in Scan Part, or in Scan Tracking when the server says every part is
  scanned (a service line needs no scan; `still_short` in `shipping/scan.py`) and no tracking number is in.
  After the last part it jumps to Scan Tracking. After a tracking scan with a part still to scan it goes back to Scan
  Part. A refused tracking scan keeps it in Scan Tracking.
- A Pick List in the flow has the same Scan Tracking box and the same finish, with a different last step: see **The
  Pick List finish** below.

**The Pick List finish** (`shipping/finish.py`, `public/js/pick_list_scan.js`). On a Pick List the finish rule is the
Delivery Note's: every part picked, and tracking or "No tracking" given, in any order, or the **Finish without
tracking** button. The packer scans the list's parts and the tracking as on a pick sheet, and one request does it
all, from server code (so Desk's "Permanently Submit?" question is not asked):

1. **Submits the Pick List.** The ERP's Scan Mode check is the gate: a list with a part not picked is
   refused with the ERP's message, naming the row.
2. **Makes the Delivery Note** with the ERP's `create_delivery`, the same as Create > Delivery Note. The ERP makes one
   draft note for each customer and address set of the list, so a list of orders for two customers makes two notes.
3. **Puts the tracking on each new note and submits it.** The note gets the Transport Receipt No and the Transporter
   (Supplier) that were on the list. With "No tracking" it gets no number; a Transporter the packer chose still goes on
   it. The one scan covers every note the list made. A note for a Pickup point is not submitted: it is marked for
   hand-over and as fully scanned, and waits for **Hand over**. A note with lines of a Pickup point and lines of
   another point is refused, and nothing is submitted: its other lines would wait for the buyer too. Make one Pick
   List per point.

A Pick List has no field for tracking, so Hub Core adds three to it, shown while the list is in the flow:
**Scan Tracking** (the box, as on a note), **Transporter** (a Supplier marked Transporter; choose it on the list,
before the last scan) and **Tracking Number** (read only, written by Scan Tracking at once, so a closed tab loses
nothing). They are only holders until the finish copies them to the notes. "No tracking" is remembered by the browser
until the list is closed, as on a note. The form is saved first when it has changes (the server reads the list as
saved).

Any step that the ERP refuses (the list, the note, the customer who must pay first, a note without a customer) undoes
the whole request: the message says "Could not <step>: <the ERP's reason>. Nothing was submitted. Fix it and finish
again." So the packer never finds a submitted list with no note, or a note without its tracking. When it works, the
packer sees "Done. <list> and Delivery Note <notes> are submitted. Scan the next sheet." The Delivery Notes made this
way are ordinary notes: they are not marked as pick sheets, because the list was scanned.
The ERP's Submit button on the list works as the ERP has it: it submits the list only, and the tracking
on the list is not used.

**Open a pick sheet by scanning its number.** A pick sheet is a document in the pack flow (the table above) that is
still a draft: a Delivery Note that "Print pick sheets" marked, or a Pick List for a delivery in Scan Mode. Its number is
its document name. Three ways open it, all with the same rule: the text must be the **exact name** of an open pick sheet
that you may read (`open_by_scan` in `shipping/scan.py`; there is no search). A submitted document, a document not in the
flow, an unknown number and a sheet you may not read all get the same refusal: "No open pick sheet has this number."

- **Scan anywhere** (`public/js/scan_to_open.js`, loaded on every Desk page). With no field focused and no dialog open,
  scan the sheet's barcode. A scanner types its keys a few milliseconds apart and ends with Enter; Desk catches a burst
  that fast, so a person typing and the keyboard shortcuts are not caught. The sheet opens, and the cursor is in its
  **Scan Part** box. A wrong scan shows a red message that goes away by itself. While a field has focus the scan goes
  into that field as before.
- **The camera button** (`public/js/scan_camera_button.js`), for a phone. The framework 16's camera icon (Lucide
  `icon-camera`) sits in the page header next to the search button, at phone widths only. It has the search button's
  background and size, and the same 10px gap as the other header buttons on every page. It opens the framework's camera
  scanner (`frappe.ui.Scanner`) and opens the sheet it reads. The framework version 16 has no hook for the header, so the script adds the
  button to each page when Desk shows it.
- **The Scan Part box** of a sheet. Text that is not a part but the exact name of another open pick sheet opens that
  sheet; the part rules above come first, so a real wrong part is refused. Each scan is written at once (see
  **Save each scan**), so only a form with other changes is saved before the next one opens (if it cannot be saved,
  it stays). So after one order the packer scans the next sheet's number into the same box.

The number of the sheet already on the screen, scanned anywhere or into its own Scan Part box, opens nothing: a short
message says "... is already open", and the sheet is neither saved nor loaded again.

**The sheet must print its number as a barcode.** Hub Core has no print format of its own for the Delivery Note pick sheet
(above), so a site's print format on Delivery Note must print the document name as a barcode, for example
`<svg data-barcode-value="{{ doc.name }}"></svg>` (the framework draws a Code 128 barcode from it).

A Pick List has the same need, and the ERP's standard Pick List format has no barcode. So Hub Core makes a Print Format
**Pick List Barcode** (`shipping/pick_list_format.py`): the list's name as a Code 128 barcode, the name in text, and a
table of its lines in the order of the list (bin, part, description, quantity in stock UOM). The format it makes
uses Chrome as its PDF generator, so the PDF has the barcode too (the default generator drops it). Scanning the paper opens
the list: the scan finds it only while it is a draft for a delivery with Scan Mode on, as for every pick sheet. It is
made once, on the first install or migrate that finds it missing, and it is not made the default: choose it in the
Pick List's print view, or set it as the default on Pick List (Customize Form). A format a user edited, renamed or
deleted is not touched or made again (site default `hub_erp_pick_list_format_made`). A company that wants another
layout makes its own Print Format with the same `<svg data-barcode-value="{{ doc.name }}">` tag. To let a packer
finish an order with no carrier by scanning, the layout can also print the No tracking code as a barcode, for
example `<svg data-barcode-value="NO-TRACKING"></svg>`; Hub Core prints nothing of it itself.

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

**Reserve stock** (after a restock). The ERP reserves by itself only when a Sales Order is submitted with stock on
hand, or when a Purchase Receipt comes from a Purchase Order made for that order. Stock from any other document
reserves nothing by itself, so Hub Core does it (see **Automatic reserve** below). When Stock Settings > "Auto Reserve
Stock" is off, or after a priority change, use the button: in "Ship queue: Back ordered", tick the orders, then
Actions > Reserve stock. It runs the ERP's
Sales Order reserve on each order still in Back ordered, one at a time in queue order, so the first orders get the
stock first. The orders now fully reserved move to Ready. With "Allow part shipments", a partly reserved
order is already in Ready: tick it there too, and Reserve stock tops up its missing lines in the same queue order.
It needs the rights of the ERP's Stock Reservation > Reserve (write on each Sales Order, create on Stock Reservation
Entry); an order you may not change is skipped with "no permission for this order". An order with a line the ERP
will not reserve (its Reserve Stock box off, or a group warehouse) stays Back ordered, and with "Fill whole orders
first" Reserve stock skips it with "a line cannot be reserved". Both actions lock each order while they work on it,
so two people running them at once cannot pick or reserve one order twice.

**Automatic reserve** (`shipping/auto_reserve.py`). While the ERP's Stock Settings > **Auto Reserve Stock** is on
(there is no setting of Hub Core's own), stock that comes in runs Reserve stock by itself, in the background after
the document is submitted. It starts from any document that adds stock to a warehouse: a Purchase Receipt, a Stock
Entry receipt or transfer, a Stock Reconciliation that raises a balance (or the cancel of one that lowered it), a
customer return, or a cancelled Delivery Note. Each line that adds stock asks for the **merged job** (see
[Merged jobs](merged-jobs.md)) for its item and warehouse, with the document as a note, so an import of many documents
shares one running job and one waiting job and never fills the framework's queue (long queue). The job runs as Administrator.
For each item and warehouse it looks only at the orders in Back ordered (and with "Allow part shipments" the partly
reserved ones in Ready) that have a line waiting for that part in that warehouse. It takes them in queue order, the same
code as the button, so both ship queue choices below apply. Each order it reserves gets a comment that names every
document of the run that brought the part in, and each order is committed on its own. An order that fails goes to the
Error Log (with the order as its reference) and the others go on. There is no nightly job and no catch-up: if the job
queue Redis loses its list, staff press **Reserve stock**.

ERP built-ins checked first: Auto Reserve Stock (only at Sales Order submit), Auto Reserve Stock for Sales Order on
Purchase (only a Purchase Receipt from a Purchase Order made for that order) and Stock Reservation from a Pick List.
None reserves for another document, a transfer or a return, or for an order already waiting, so the job
adds that and nothing else.

**Two choices in Stock Settings**, right after "Auto Reserve Stock" (`shipping/settings.py`):

- **Ship Queue: Partly Reserved Orders**: "Ship whole orders only" (the default) or "Allow part shipments". With part
  shipments, a partly reserved order is Ready too, and its pick sheet carries only what is reserved. Changing it
  works out the stage of every open order again, in the background.
- **Ship Queue: Reserve Stock After a Restock**: "Fill whole orders first" (the default) skips an order whose missing
  lines the free stock cannot fully cover, so stock is not spread over orders that still cannot ship. "Spread in
  queue order" lets each order in turn take what it can, and an order that got nothing is skipped with "no free
  stock" or "a line cannot be reserved" (the ERP's "Allow Partial Reservation" applies).

The ERP reserves stock only in the warehouse of the order's line, never in a group warehouse. Keep each part's stock
in the warehouse its Sales Order lines use (the Item's default warehouse), or nothing gets reserved and every order
stays Back ordered.
