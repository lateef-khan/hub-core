# Ship queue: open a pick sheet by scanning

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
