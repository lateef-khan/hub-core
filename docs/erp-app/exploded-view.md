# Exploded View

A parts drawing of a machine, with a hotspot at each numbered callout. The viewer (see [The viewer](#the-viewer) below) lets a person
click a callout and see the parts it names. The record, the join, the importer, the Desk viewer, the hotspot editor and the
shop's drawing page (see [Parts diagrams in the shop](#parts-diagrams-in-the-shop-exploded_viewshoppy) below) are here. The module is **Hub ERP**.

**Exploded View.** Named by its `title` (unique, for example `AB12-XY345`).

| Field | Holds |
| --- | --- |
| `item` | The machine (an Item) |
| `bom` | The BOM whose lines the callouts name. Empty: the Item's default BOM (`get_default_bom`). It must be a BOM of `item` and not cancelled |
| `show_in_shop` | **Show in shop**, off by default: the shop shows the drawing to every visitor (see [Parts diagrams in the shop](#parts-diagrams-in-the-shop-exploded_viewshoppy)). Tick it once the hotspots are checked |
| `drawing` | The source PDF (Attach) |
| `drawing_svg`, `drawing_png` | The drawing for the web and the motion picture, made by the import (read only; see "Import from PDF") |
| `import_status`, `import_report` | The state and the report of the last import (read only) |
| `page_width`, `page_height` | The PDF page in points (72 to the inch). Every hotspot number is in the space of this page; hotspots need both |
| `turn` | Which way up the drawing is: the degrees (0, 90, 180 or 270) to turn the page clockwise to read it upright. Empty: `import_turn`. A person chooses it to correct the import, or for a drawing with no BOM numbers to find the way up by; the import reads the page at it and keeps it |
| `import_turn` | The turn the last import found (read only; see "Sideways drawings" below) |
| `hotspots` | Table of **Exploded View Hotspot** |

**Exploded View Hotspot.** `callout_number` (Data: the number printed at the callout), `x`, `y`, `w`, `h` (the box in
points from the page's top left; `w` and `h` above 0), and `anchors` (JSON: where the leader line ends). Many hotspots may
share a number; the drawing's 95 can be drawn 18 times. The import also fills `source` (where the callout came from),
`ocr_text` (what OCR read) and `checked` (a person has looked at it).

**The callout field.** Hub Core does not know which BOM Item field holds the number. **Exploded View Settings** has
"BOM Item field that holds the callout number": a list of the BOM Item fields that hold text or a whole number (Data,
Int, Small Text, Select), so a company's own custom field is among them. A company sets it in its setup, for
example to `supplier_part_no`. Empty by default, and then no hotspot gets a line. Saving a field that is not in the list is
refused.

**Import from PDF.** A button on the form, when the Drawing (PDF) is attached and saved. It runs
`hub_erp.exploded_view.job.import_from_pdf` as a background job (queue `long`, 30 minutes), as the user who pressed it.
The job reads page 1 of the PDF and writes, on the record:

| What | How |
| --- | --- |
| `drawing_svg` | The page's drawn lines and shapes as one compact SVG, in the PDF's points (1 unit to 1 point, origin at the top left, the space of the hotspots). Paths of one look are joined, so a large drawing's 50,000 paths can be a few elements and a few MB. Text and pictures on the page are left out; the report counts them. A page with no drawn lines (a scan) has its picture in the SVG instead, and so does a page with too many lines for one file (see "What is not read") |
| `drawing_png` | A grey picture of the page, 3600 pixels on its long side (about 640 KB), for a viewer to show while its camera moves |
| `page_width`, `page_height` | The page in points |
| `hotspots` | One row for each callout: the box, `anchors` (the leader line ends), the suggested number, `source`, `ocr_text`, and `checked` off |
| `import_report` | The counts, and what to look at (below) |

The SVG and the PNG are private files of the record. The shop's drawing page serves the PNG and the SVG of a drawing it shows
through its own call (`shop.drawing_file`). It never sends the PDF.

The import reads the PDF only when the user can read every File row with its URL. The framework gives the same private URL to
the same bytes uploaded twice, so a PDF that is also attached to a record the user cannot read is refused: the status
is Failed, and the report says: "This PDF is also attached to a record you cannot read. Ask an administrator to give
you read access, or to run the import." The same goes for a private file with no record that the user cannot read: on
save, the framework would attach that file to the view, so the view hides the link from the framework's attach hook, and the file
is left as it was.

The import also reads the BOM, to match the callouts. A user who cannot read that BOM gets the status Failed, and the
report says: "You cannot read BOM <BOM>, so the callouts cannot be matched to it. Ask an administrator to give you read
access to BOMs, or to run the import."

*Finding the callouts.* The vector data comes first, and OCR only reads what the vector data cannot say:

1. If the page has a **text layer**, a run of characters that is a callout number (read in the PDF's order, across
   or down the page) is a callout with exact text. A number drawn twice in one place (a bold) is one callout, and a
   page-picture read (step 3) that is no bigger than a callout and at least half inside it is not taken.
2. Otherwise each small black filled shape of the commonest height is a callout (a drawing program stores digits as
   shapes). The shape's **box is exact**. Shapes side by side on one line are one callout. Its digits are read by
   **tesseract** as a suggestion: the shape is drawn alone, black on white at 360 dpi, so the part lines that touch the
   number are not in the picture. Callouts with the same outline name the same number, so each outline is read once.
3. **The page as a picture.** The whole page is drawn grey at 300 dpi and tesseract finds the numbers on it (sparse
   text, digits only, and the letters that end a BOM number: see "The number" below), each with its box. A drawing
   whose numbers are drawn with lines (a CAD line font: some drawings) has no shapes for step 2,
   and an image-only PDF (a scan) has no drawn lines at all; this read is how their callouts are found. The page is read
   again at 200 and 400 dpi, as each read finds about two thirds of the numbers and not the same two thirds, and again
   at 200, 250 and 500 dpi with its lines made 0.3 points thinner on each side: a line font draws its digits as thick as
   the part lines, and tesseract misses many of them until they are thinner (on some sideways drawings the
   import names far fewer BOM numbers without these reads). Where the reads disagree the number most of them
   read is taken, but a read that is part of a longer BOM number read there at a confidence of 70 or more has no vote:
   OCR often reads only the "63" of a 163 drawn with lines, and 63 is on the BOM too. A read with a digit-sized piece of
   ink right beside it on its line, and no part line going past, is read again on the thin pictures, widened to take the
   ink in; the longer read is taken when it is a BOM number that starts or ends with the first ("76" of 176). Two reads
   of one number whose boxes touch, and a read inside a longer one that holds its digits, are one callout. A BOM number
   is taken at an OCR confidence of 30 or more, any other number only at 80 or more, and a lone digit that only one read
   finds only at 80 or more (OCR reads a bolt head as a "4"); when the drawing's leaders are found, a lone digit that
   only the picture found and no leader starts at is not taken either. These callouts are taken
   when they name more of the BOM's numbers than steps 1 and 2 do (always on a scan), beside the ones those steps found.
   An outline callout that OCR left unread, or read as a number the BOM does not have, takes the BOM number the page
   picture has in the same place. Digits set far apart (each its own shape group) that the picture reads as one BOM
   number are joined into one callout. And when fewer than 30 % of the picture's BOM numbers (leaving out those at a
   step 1 callout) sit on a small black shape of their size, the shapes are not the callouts (bolt heads, or pieces of
   numbers drawn with lines): only the shapes whose own read is the number the picture reads on them are kept, and the
   report counts the others.
4. **Sideways drawings.** Many A4 drawings are drawn on their side: every number reads from bottom to top, or top to
   bottom. The page picture is read as it is and turned a quarter each way, and the turn whose read names the most BOM
   numbers is the drawing's way up: it must name at least 5 more than the page as it is, and 1.5 times as many, so a
   drawing the right way up is not turned. Steps 1 to 3 then read the page turned upright, and the boxes and leader ends
   are turned back. The hotspots are always in the page's own space; the viewer turns the page upright by the same turn
   (see "The drawing" below). The import writes the turn it found to `import_turn`, and the report says the drawing was
   turned. When the form's `turn` is chosen, the page is read at that turn (180, upside down, too) and there is no vote.
5. A page with nothing on it (no drawn lines and no picture) is not supported. An image-only PDF needs tesseract: without
   it the import fails, and the report says "Not supported here: image-only PDF".

*Leader lines.* A leader's end is the far end of a line that starts at the callout's box. A drawing usually draws leaders
thinner than part lines, so the stroke width whose lines most often start at a callout is taken as the leaders'. When
none stands out (the leaders are as thick as the part lines), the width that reaches most callouts is taken, and only
lines up to 60 points long count.

*What is not read.* A drawing may draw past the page's edge, where nobody sees it. A callout with less than half its box
on the page is left out, and one with more is cut to the page, so a row never starts left of or above the page (an X or
Y below 0 is refused when the row is saved). A filled shape with no area and no visible outline (a hairline some drawing
programs write as a fill, by the hundred thousand) is not read: it is no digit, and an SVG does not draw it. When the
page's lines would still make an SVG larger than the limit a File insert allows (10 MB, or the site's `max_file_size`), as
with a scan traced to one tiny square for each pixel, `drawing_svg` is one picture of the page at the same size and the
report says so.

*The number.* A tilde is a dash (`11~3` is `11-3`, as the BOM writes it). When the BOM writes a part's numbers with a
letter after the digits (`51L` and `51R`, its left and right), a callout may end in such a letter, and OCR may read it;
on a drawing whose BOM has no such number, a callout is digits only, so a note such as `4X` is not one. When the BOM
has callout numbers, a read that is not one of them is read again: without the digit limit (a note such as
`15 -(106PCS)` is text, and `78(6PCS)` is 78), then as a slip put right to the one BOM number it can mean (`719` for
79, or `1~21` for 11-21: OCR drops the first 1 of 11; the dash of a range is never taken out, so `1~21` is not 121),
then at other sizes. The raw read stays in `ocr_text`. OCR is a suggestion: it misreads some
numbers (the "1" of the TK700 drawing as "4", "77" as "7"), and a misread that is another BOM number is not seen by any
check. The report lists the BOM numbers that no callout has, which is where such a misread hides.

*Matching.* The numbers are matched to the BOM lines the way `get_view` does (the BOM Item field of Exploded View
Settings, the view's BOM or its Item's default BOM). The report says how many callouts matched, lists the numbers
that are not on the BOM (with how many callouts each), and the BOM numbers with no callout. In the hotspot table a
callout with no BOM line is red.

*Checking.* Every imported hotspot is a suggestion with `checked` off. A person looks at the table (and later at the
editor), fixes what is wrong and ticks `checked`, or uses "Hotspots > Mark all as checked". Import again later and the
checked hotspots stay as they are; the others are replaced, except that a new callout on top of a checked one is not
added. The files are replaced.

*Without tesseract* the import still places every box it finds in the vector data, with the number `?`, and the report
says so. It does not read the page picture, so it finds no way up: only a `turn` chosen on the form turns the page.

*Libraries and licences.* Permissive only; nothing AGPL (not PyMuPDF or mutool). **pypdfium2** (BSD-3 and Apache-2.0,
with PDFium) reads the vector data and draws the PNG, and **Pillow** (MIT-CMU) draws the digits for OCR. Both come with
the ERP (pdfplumber needs pypdfium2) and the framework, so the app lists neither. **tesseract** (Apache-2.0) is a program, not a
Python package, and about 30 MB: the company ERP image installs it with apt (`tesseract-ocr`,
`tesseract-ocr-eng`; the kit's `image/Dockerfile` does, as root, then back to `frappe`), and so does the test-site
tool's `site.Dockerfile`. A company whose own Dockerfile builds the image must add the same step.

**PDFs with a path in front of the header.** Some drawing PDFs begin with the network path they were saved from, then
`%PDF-1.6`. Readers accept that, but the framework's upload check for JavaScript in a PDF (pypdf) does not: it failed with
"Cannot find Root object in pdf" on both drawings tried, so they could not be attached at all. `exploded_view/pdf_file.py`
is mixed into File (`extend_doctype_class` in `hooks.py`, as the S3 app does) and runs the same check on the bytes from the
header on. The file is saved as it was uploaded, and a PDF with nothing in front is checked as before.

**Checking it on a site.** `exploded_view/__tests__/test_live_import.py` runs the import on a small PDF written by hand
(with OCR faked), and the rest of `exploded_view/__tests__` checks the reader, the callouts and the SVG against that
PDF's own numbers, with no site. The real drawings used while building it are not in the repository.

**`hub_erp.exploded_view.api.get_view(name)`** (whitelisted, for signed-in staff, not for guests). It returns the
view's fields, `turn` (the form's `turn`, else `import_turn`, else 0), `bom` (the one used), `callout_field`, and `hotspots` in order. Each hotspot has its box, its `anchors`
as data, and `lines`: the lines of the BOM whose callout field matches the hotspot's number (`rule.match_key`: text with
spaces trimmed, a tilde as a dash, and no leading zero in a run of digits, so the BOM's `43~01` matches the drawing's `43-1`
while `51L`, `51R` and `51` stay apart), in the BOM's order. The match only compares: the BOM and the hotspot keep the number
as they write it. One number may have several lines, and a callout that names no line has an empty `lines`.
A line has `name`, `idx`, `item_code`, `item_name`, `qty`, `uom`, `stock_qty` (the quantity in the part's stock UOM), `stock_uom` and `bom_no`. The caller needs the right to read
the view and its BOM.

**`get_view` also gives `callouts`**: every callout number of the BOM with its lines (`{"7": [{item_code, ...}]}`), also the
numbers no hotspot has. The editor uses it to tell a number the BOM has from one it lacks, and to list the BOM numbers with no callout.

**Rights.** System Manager, Item Manager and Manufacturing Manager create, change and delete. Stock Manager, Stock
User, Manufacturing User, Sales User and Purchase User read. Track Changes is on. The only guest calls are the shop's
(`exploded_view/shop.py`), and they answer only drawings with "Show in shop".

**Item form.** The Item's "Connections" lists its Drawings (`override_doctype_dashboards` in `hooks.py`), with a count
and a New button that fills the Item.

## The hotspot editor

The **Exploded View** form has a section **Edit on the Drawing**, shown once the record is saved and has a drawing and a page size
(the import sets the size). It is the viewer of the next section with an editor on it: the same camera, search and theme
variables. It changes the rows of the form's Hotspots table, so the record is saved like any record (the Save button of the
editor, Ctrl+S, or the form's Save); nothing is written before that.

| To | Do |
| --- | --- |
| Select a callout | Click its box. A search hit, the "Next unchecked" button and the number chips fly the camera to it; a click on a box does not move the camera |
| Move it | Drag the box. The arrow keys move it 1 point, 10 with Shift |
| Resize it | Drag one of the eight handles of the selected box. The opposite edge stays; a box stops at 2 points and at the page edge |
| Add one | "Add callout" (or `a`), then click the drawing, or drag a box. A click makes a box of the median size of the boxes there are. A chip in "BOM numbers with no callout" does the same with that number already set |
| Set the number | Type it in "Callout number" and press Enter. A tilde is a dash (`11~3` is `11-3`) and spaces round it go, as in the import |
| Delete it | The Delete or Backspace key, or "Delete callout" |
| Undo, redo | The tool buttons, Ctrl+Z, Ctrl+Shift+Z or Ctrl+Y (200 steps; saving forgets them) |

A box you add, move, resize or renumber is marked **Checked**, so an import again keeps it. An added box has source "Editor" and no leader end (the editor does not draw leader ends: the callout is placed
by its box). Colours on the drawing: a dashed box is not checked yet, red is a number no BOM line has, or no number at all. A callout with no number
cannot be saved (the field is required). The side panel with nothing selected counts the callouts, the unchecked ones, the numbers not on the BOM, and
lists the BOM numbers that no callout has.

**Look.** The editor adds no look of its own. Its buttons are Desk's (`btn btn-default btn-sm`, `btn-primary` for Save and for the Add tool
while it is on, `btn-danger` for Delete callout), its inputs are `form-control input-sm`, and the corners are the framework's `--radius-lg` (pane and
side panel), `--radius` and `--radius-sm`. In the form the pane takes the shape of the page (`--ev-aspect`, the page's width over its
height, which the viewer sets), so the whole drawing fills it from the top on open, up to the height of the window.

**The code** is in `public/js/exploded_view/`. The geometry is `boxes.js` (move, resize, draw, the handle under a point; every box stays on
the page, with hundredths of a point), the callouts and their undo are `store.js`, how a number meets the BOM is `callouts.js`, and how the
editor's callouts become the form's rows is `rows.js` (`planRows` says which rows to add, change and remove). They have no DOM and are tested with
numbers worked out by hand (`__tests__/`). `editor.js` is the DOM part. The viewer is given the editor as `edit`; it hands it the pointer gestures on the
drawing and the keys, and shows the editor's side panel and tool buttons. `exploded_view.js` of the doctype joins it to the form (`apply_spots`).
To mount it elsewhere: `hub_erp.exploded_view.createEditor({spots, callouts, onChange, save})` and `mount(host, {view, edit})`, with
`hub_erp.exploded_view.rows.{spotsFromRows, viewRows, planRows}`.

**Not in the editor:** leader ends (the `anchors`) are kept as the import made them, never edited.

## The viewer

The Desk page **Exploded View** (`/app/exploded-view-viewer/<Exploded View>`, and `?callout=<number>` to fly to a callout)
shows the drawing with a box at every callout. A click on a box, a search hit, or the ‹ › buttons (for a number drawn in
several places) flies the camera to the callout and opens the part card with the BOM lines that carry the number:
name, part code (a link to the Item), quantity in the machine, and the ERP's price and stock. It is for the roles that
may read an Exploded View. Where it opens from:

- the **Exploded View** form: the "Open in the viewer" button (once the record has a drawing);
- the **Item** form: "See it on the drawing", when a drawing's BOM has the Item with a callout number that the drawing
  has a hotspot for. It opens the viewer at that callout, and is a list when the part is on more than one drawing;
- the **BOM** form: "Open the drawing", for the drawing whose BOM it is.

**Layout.** One header row: the drawing's name with its counts ("342 callouts · 155 parts"; with a BOM, the name's tooltip
says "Drawing … · BOM …"), then the search. The zoom buttons (+, −, ⤢ for the whole drawing) sit in the drawing's bottom-right
corner, and their tooltips name the keys and the drag. Until a callout is picked the drawing takes the whole width. The part
card shows only while a callout is picked. Its head is the callout number and the part's name, and its × (or Esc) goes back to
the whole drawing. When the viewer is 900 pixels wide or more, the card takes a column of its own beside the drawing. When it is
narrower, the card floats over the drawing's right edge, and the camera frames the part in the part of the drawing still in view.
The zoom buttons stay in the bottom-right corner, and the card is shorter by their height so it never covers them.
When no BOM Item field holds the callout number (Exploded View Settings), a short dark note on the drawing says so.

**Camera.** `{centre, scale}` in PDF points. `flyTo` is the one transition for every move: it starts from where the camera
is now (even mid-flight), follows the smooth zoom path of van Wijk and Nuij (the one d3-zoom uses, so position and scale
move together and a long trip pulls back a little), eases in and out with no overshoot, and takes 480 to 950 ms by
distance. A new move cancels the one running. Zoom out stops at the whole drawing, zoom in at 10 pixels per point (or 12
times the overview if that is more), and the centre stops 40 pixels past the paper edge. With "reduce motion" on, a move is
one step. Drag pans, the wheel and a pinch zoom, a double click zooms in; Esc is the whole drawing, `+` `-` zoom and `/` is
search (keys work while the viewer has focus).

**Search** matches the callout number, the part code and the part name of the first BOM line; the exact callout comes first,
then the exact code, then callouts and codes that start with the text. `11~3` is read as `11-3`, as the drawing writes it.

**Price and stock** come from the ERP when a callout is picked, never from the drawing: the price is the Item Price of the
Selling Settings price list that holds today (a quantity break, a price in another UOM, and a price for one customer, supplier or batch are not used), and the stock is the Bin
quantity in the Buying Settings stock warehouse (every warehouse when none is set), less what customer orders have
reserved. No price shows "No price", never a made-up one. `get_part_info(item_codes)` gives both, `drawings_for_part(item_code)`
and `drawings_for_bom(bom)` find the drawings for the buttons above.

**The drawing.** The viewer draws the source PDF in the browser with pdf.js (Apache-2.0, `pdfjs-dist`). Everything that knows the
drawing is a PDF is in `public/js/exploded_view/drawing.js`. It draws the page upright, turned by the view's `turn`; the
hotspots stay in the page's own space, and `public/js/exploded_view/turn.js` maps points, moves and boxes between the two
(pointer drags and the editor's arrow keys move a box as it shows on the screen). `openDrawing(view)` returns the page size, the turned size (`shown`), a picture of the
whole page (`motion`, drawn once at 3 pixels per point, which the browser only scales while the camera moves) and
`sharpen(region, pixelsPerPoint)` (the part on the stage drawn at its size, laid over the motion picture 250 ms after the camera
stops, only when the camera is closer than the motion picture reaches). The page is read from the file on the record (`drawing`),
by the user's session, so a private file works. A view with no `drawing` but a `drawing_png` (the shop's) is drawn from the
importer's pictures instead: the PNG is the motion picture, and the sharp picture is cut from the SVG (`drawing_svg`, in the
page's points), or from the PNG when there is no SVG. Both pictures are of the page as it is, so they are drawn turned by the
view's `turn`, as the PDF is.

**Mounting it elsewhere.** `frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"])`, then
`hub_erp.exploded_view.mount(element, {view, partInfo, callout, itemUrl, translate, locale, edit})`, where `view` is the answer of
`get_view`, `partInfo(itemCodes)` a promise of `get_part_info`'s answer, and `edit` the hotspot editor (see above). It returns `select(callout)`, `reset()`, `setHotspots(rows, keep)`, `camera()`,
`refreshActions()`, `note(text)` (a short line on the drawing, "" for none), `whenReady` and `destroy()`. The option `onSelect(callout|null)` says when the selection changes, and `headButtons` (nodes) go at the end of the header row. The shop's
page also gives `lineView(line)` (its block for each BOM line: `{node, show(info)}`) and `openLabel` (the label of the button to the
first part's page; with no `itemUrl` address there is no button). With `openButton: false` the part card has no such button either; the Item Explorer's Drawing pane passes it when the company app sets `hub_erp_hide_drawing_open_item = True` (see [Feature keys](company-hooks-features.md)). The option `lineAction` (`{label, doneLabel, isDone(line), run(line)}`) puts a button under each BOM line of the part card; the Item Explorer's Drawing pane uses it for "Add to Picked", and `refreshActions()` repaints the buttons after what `isDone` reads has changed. The buttons are Desk's own (`btn btn-default`, `btn btn-primary`)
and the stock is Desk's `indicator-pill` (`In stock: <qty>`, `Out of stock`). The rest of the style takes every colour, radius
and shadow from the site's theme variables (`--primary`, `--fg-color`, `--border-color`, `--text-muted`, and the framework's
`--radius-sm`, `--radius`, `--radius-lg`), so a theme restyles it.

**Speed** (a large drawing: one A3 page, about 55,000 paths, about 340 callouts; headless Chrome, no GPU, on a busy build machine): a
move takes 59 to 66 frames over 1.1 s, a median frame of 16.7 ms and a worst frame of 17 to 67 ms (one slow frame, on the first move);
drawing the sharp picture at 10x takes about 190 ms and costs no frame above 34 ms. Opening the drawing is the slow part:
pdf.js draws the whole page once, which took 4 to 8 s with the page frozen in half-second steps, behind a "Drawing the page…" note.
The importer's ready-made PNG or SVG (`drawing.js`) is meant to remove that wait.

**Known limits.** The red stamp's Chinese text on a drawing is not drawn: pdf.js needs its character maps for it
(`cMapUrl`), which the bundle does not carry. The highlight is the callout and its leader end, not the part's outline (the PDF has no
part shapes).

## Parts diagrams in the shop (`exploded_view/shop.py`)

A customer opens a finished good's drawing in the shop, picks a number and buys the part. Every visitor sees it, guests too.

**Which drawings show.** A drawing shows only when both say yes:

- **Show in shop** is ticked on the Exploded View. Staff tick it once the hotspots are checked. It is off by default.
- Its finished good (`item`) is one the shop's **finished good filter** lists: Shop Finished Good Filter Settings (see [Finished good filter](shop/finished-good-filter/index.md)). That is a default, active, submitted BOM and the filter's
  conditions. So the filter decides which finished goods may have a drawing in the shop, and the box decides which drawings are ready.
  A drawing of a finished good the filter leaves out never shows, even when ticked. With no finished good filter, no drawing shows.

The site must also name the callout field (Exploded View Settings), and the drawing must be imported (it needs its motion PNG). There is no second set of settings.

**Where customers find it.**

| Where | What |
| --- | --- |
| Above the product list, with finished goods picked in the finished good filter | A card for each picked finished good that has a drawing: the drawing's picture, "Parts diagram", the finished good's name and "Open the drawing". One finished good is one card. Two or more are a carousel, one card at a time: swipe on a phone, or the ‹ › buttons and the dots. The first time in a visit the row becomes a carousel (a second finished good with a drawing is picked), it scrolls half a card to the left, stops a moment and comes back, once, in 1.2 s. Not with "reduce motion" on. A finished good with no drawing has no card |
| A part's page, "Fits N finished goods" | "See it on the drawing (37)" beside each finished good whose drawing shows the part. It opens the drawing at the part's first callout |

**The page** is `/parts-diagram/<finished_good>` (`www/parts_diagram.py` and `.html`, `website_route_rules` in `hooks.py`). Add
`?drawing=<Exploded View>` for one of several drawings of a finished good: the page then lists them all, and with no `drawing` it opens
the first by title. `#<callout>` flies to a callout, and every pick writes it. So back, a shared link and guest checkout's reload
come back to the same part. A finished good with no drawing in the shop is "not found". The breadcrumb is Home › All Products ›
the finished good (the list with the finished good ticked), and "All parts for this finished good" goes there too.

The page is the viewer (`parts_diagram.bundle.js`, `public/js/exploded_view/shop_page.js`) with a buy panel in place of the Desk
one. On a phone the drawing fills the screen. A picked number opens the panel as a bottom sheet under the drawing, and the
drawing gets shorter and keeps the callout in view. The sheet's × closes it.

**The buy panel** follows Webshop's rules (`public/js/exploded_view/shop_panel.js`), so it never sells what the part's page would not:

| Case | The panel shows |
| --- | --- |
| In stock, priced | The price, "In stock" (with the count when Webshop shows counts), a quantity and **Add to cart** |
| Out of stock | "Out of stock", and the button is off. With "Allow items not in stock" in Webshop Settings, Add to cart shows |
| On backorder | "Available on backorder". Add to cart only with "Allow items not in stock" |
| No price | "Price on request" and "Ask us about this part" (`/contact`). No Add to cart |
| Price hidden for guests | "–" for the price, and a "Sign in to see the price" button to the sign-in page and back |
| Not sold online (no published Website Item) | "Not sold online" and "Ask us about this part". The name and code still show |
| One callout, many parts | One block for each BOM line, each with its own price, stock and button |

The price and stock are Webshop's `get_product_info_for_website`, so the shop's price list, Pricing Rules, "Hide Price for
Guest" and the website warehouse apply. Add to cart is Webshop's `update_cart`. It sets the part's quantity in the cart,
so the panel asks for what is in the cart plus the quantity picked, and shows "In your cart: N". A guest's first Add to cart
starts guest checkout and reloads the page (see [Guest checkout](shop/guest-checkout/index.md)). The address keeps the callout, so the drawing comes back at it
and the part is added. A signed-in customer adds in place: "Added to your cart · View cart".

**Guest calls** (`allow_guest`). They read with no permission test, and they answer only drawings that show:

| Call | Answers |
| --- | --- |
| `shop_drawings(finished_goods)` | The cards: for each picked finished good (at most 100) with a drawing, its name, the first drawing's title, picture, `turn` (the card turns the picture upright, as the page does) and page address |
| `shop_drawings_for_part(item_code)` | The part-page links: `{finished_good: {title, callouts, url}}`. Nothing for a part that is not published |
| `part_offers(item_codes)` | The panel: Webshop's price and stock for at most 20 published parts, and the Webshop Settings the panel follows |
| `drawing_file(view, kind)` | The motion PNG (`kind` "png") or the SVG ("svg") of a drawing that shows. The SVG is sent as a file to download, so opening its address shows no page. Only the File attached to that Exploded View with that address is sent, so a private file of another record never is. The source PDF is never sent |

The page itself carries the view (`shop_view`): the drawing's size and `turn`, the callouts that name a part, and for each BOM line only
`item_code`, `item_name`, `qty`, `uom` and `route` (its shop page), and the PNG's and SVG's `drawing_file` addresses. The BOM's
name, the private file addresses and the PDF are not in it: `drawing` is blank, and the viewer draws the pictures.

**Known limits.** The page downloads the PNG and the SVG on every visit (no cache header), and the card's picture is the import's
3600-pixel PNG, shown small. A finished good with several drawings has one card, for its first drawing by title.
