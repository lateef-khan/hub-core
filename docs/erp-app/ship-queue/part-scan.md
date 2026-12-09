# Ship queue: the part scan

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
  [Barcodes](../barcodes.md)). When a package has no barcode, typing the part number into the same box and pressing Enter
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
