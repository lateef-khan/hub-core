# Ship queue: tracking and finish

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
