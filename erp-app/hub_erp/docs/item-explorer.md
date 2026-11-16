# Item Explorer

The screen was called "Parts Explorer" before. It is the Item Explorer everywhere now: the page `item-explorer`, the Python
package `item_explorer/` and `public/js/item_explorer/`. The settings DocType is **Item Explorer Settings**. The old route `/app/parts-explorer`, the old hook and the old DocType name are gone, with no alias. The hook `hub_erp_item_explorer_filters` that replaced the old one is gone too: the text boxes under the column headings do its work (see "Filters under the column headings"); a company's `hooks.py` that still names it is ignored.

A parts grid in place of a report for each question. It is a Desk page, **Item Explorer** (`/app/item-explorer`,
module Hub ERP). The code is in `item_explorer/`: one row builder behind the whitelisted calls
(`item_explorer/api.py`): `get_page`, `get_columns` and `get_children` for the page's grid, which loads more rows as
the user scrolls (see "Paged rows"). The page shows in the Stock sidebar (see [Where the screens are](screens.md#where-the-screens-are)). The page replaced a Script Report of the
same name.

**The page.** `hub_erp/page/item_explorer/` has Desk's own page head and filter controls (Item Group,
Warehouse, BOM, Compare with, and the **Filter** button with its clear **x**, in one row, as a list view has them). Under them is a Vue grid (`public/js/item_explorer.bundle.js`,
`public/js/item_explorer/`) built on TanStack Table, Virtual and Query. Its filter boxes, sort, picks and Picked tray
are in `public/js/explorer_grid/`, which the Contractor Explorer uses too. Its scrolling part, with the paging, is the shared
list `public/js/virtual_list/VirtualList.vue` (see [the frappe-ui pages](frappe-ui-pages.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)),
which Field Service uses too. It draws only the rows on screen, asks the server
for the next page when the user scrolls near the end of what it has, opens a row (a machine, a part with its own BOM, a
part with alternatives) with `get_children`, and keeps the answers it has read in the page's one data store (see
[Getting data](frappe-ui-pages.md#getting-data)): going back within 5 minutes to a filter, a sort or an open row seen before asks
the server nothing. Refresh forgets them, and a saved change to an Item marks them old, so the rows on screen are read again. A column header sorts on the server, for the Item's own
columns (see "Paged rows"). The user drags the right edge of a heading to make its column wider or narrower. The grid is styled with Desk's own CSS variables, so it follows light and dark mode. It
does not use Frappe UI.

- **Loading.** The grid has no "Loading..." line, so the rows never move when it loads. While it loads (first rows, a sort, a
  filter change, Refresh, the next page), the icon of the page's Refresh button turns and the button says `aria-busy`
  (`explorer_grid/busy_button.js`). The Contractor Explorer does the same.
- **Picking parts.** The first column of the grid is a tick box. A part is picked once, whichever row of it was ticked,
  and every row of that part shows the tick; the picks are kept by item code, outside the rows, so they stay across
  scrolling, paging, a sort, a filter change and Refresh. The **Picked** tray (`explorer_grid/PickedTray.vue`) sits under
  the grid, as wide as it, so the grid keeps its whole width: a bar with the count ("5 picked"), the stock warnings,
  **Clear**, **Show picks** and **Make**, and over the bar, when **Show picks** (or a warning) opens it, a sheet that lists
  each pick in full: Item, Item Name, the quantity to type, the stock UOM, Available, and a button to take it out. A pick
  that stands for another part has an **Alt** mark (hover: `alternative for <part>`). The user drags the sheet's top edge
  to make it taller or shorter; the grid gets shorter or taller by as much. A part is first picked with its BOM quantity
  in the part's stock UOM; an alternative takes the quantity of the line it stands for; a part with no BOM line starts
  at 1. The bar's **Make** menu (Sales Order, Material Request, Purchase Order; on the page only)
  opens a new order with the picks, through `public/js/item_explorer/add_to_table.js`: each part goes in through
  ERPNext's own `item_code` trigger (the price, warehouse and the rest fill in as when a person types the part), then
  its row's UOM is set to the stock UOM and the quantity written, so the Item's Sales UOM or Purchase UOM does not turn
  a tray quantity of 10 Nos into 10 Boxes. A Sales Order asks for the Customer first. A quantity of 0 or less is
  refused, and a part that is on two rows of the order is left alone and named. `hub_erp.item_explorer.make_order` is on
  the bundle for a page that picks parts. `hub_erp.item_explorer.add_to_table(frm, picks, {table_field, uom_field})` fills a form's
  table (a table with no UOM passes `uom_field: null`), and `hub_erp.item_explorer.pick({...})` opens the explorer in a dialog for the
  case's item picker (see [Service: the pickers of the case](service/pickers.md#service-the-pickers-of-the-case)).
- **Rows per call** (page menu) is the user's page size. It is a user setting (`item-explorer`, `page_size`), 100 until
  the user sets one, and the site's **Max rows per call** is the most it can be.
- **The Drawing pane.** When the chosen BOM has an Exploded View (`hub_erp.exploded_view.api.drawings_for_bom`: a drawing
  of that item whose BOM is the chosen one), a **Drawing** button appears in the page head, as on the BOM form: one drawing
  is a plain button, several are a group of buttons, one for each, and the one in the pane is marked. The button opens the viewer (`hub_erp.exploded_view.mount`,
  see [The viewer](exploded-view.md#the-viewer)) beside the grid and the same button closes it again (a group has **Hide drawing**); the pane's own header
  has the same close button and a link to the full-page viewer. A blue "This BOM has a drawing" hint stands beside the
  button until the user has opened a drawing once (user setting `drawing_seen`). In a list of all Items, a machine row whose
  default BOM has a drawing (and a BOM line whose sub-BOM has one) has a drawing icon after its BOM pill: a click chooses
  that BOM and opens its first drawing (`Row.drawing`, set by `exploded_view.parts.boms_with_drawing` for the whole page in
  a few queries). The line above the grid holds only what a compare says, or that a compare needs a BOM.
  A new BOM closes the pane. A link opens it with `frappe.set_route("item-explorer", {bom: "...", drawing: "<Exploded
  View>"})`. The pane and the grid are joined by the BOM Item row: the viewer's lines (`get_view`, joined by the BOM Item
  field of Exploded View Settings) and the grid's rows both carry the name of their BOM Item row (`bom_item`). The rules are
  in `public/js/item_explorer/drawing_link.js`, the DOM in `drawing_pane.js`.
  - *Click a callout:* the grid rows of that callout's lines are highlighted (blue, with a bar on the left) and the grid
    scrolls to the first. A row that is not loaded yet is looked for: the grid reads the next pages until it comes. When it
    has all its rows and none is the part (text under a column heading, or an Item Group, hides it), the note above the drawing says so.
    When a next page fails to load, the grid stops looking and the note says the same.
  - *Tick a row:* the drawing flies to the row's callout and the row stays where it is. A row that has no callout on this
    drawing (an Item listed alone, an alternative, a line of a sub-BOM) says so in the note. When a number is drawn in
    several places, the drawing flies to the first.
  - *Add from the drawing:* the panel's **Add to Picked** under each BOM line puts the part in the Picked tray, with
    the line's BOM quantity in the part's stock UOM, as a tick on its row would; the button then reads
    **Picked** and is off, also after the tray takes the part out (it turns on again). The part's row shows the tick.
  The pane needs the right to read Exploded Views; without it the button and the icons never show.
- The page opens with its controls filled from `frappe.route_options` (`frappe.set_route("item-explorer", {bom: "..."})`,
  or a link to `/app/item-explorer?bom=...&compare_with=...`). All of them are set before the grid asks the server, so it
  asks once.
- The pure logic (the order of the rows, the cache keys, when to ask for the next page (`virtual_list/paging.js`), the columns) is in plain
  JavaScript with tests: `npm test` in `erp-app/hub_erp` (Vitest). The test that mounts the grid itself is
  `frontend/src/desk/item_explorer_grid.test.js`, because the `frontend` package has Vue: `npm ci` here, then `npm test`
  in `frontend`.
- **Build.** The bundle imports `@tanstack/vue-table`, `@tanstack/vue-virtual`, `@tanstack/vue-query` and `@tanstack/query-core` (the shared store), pinned in
  `package.json` and `package-lock.json`. Vue is Frappe's own copy (`frappe/node_modules`, 3.3.x), so `package.json`
  does not list it, and `.npmrc` stops npm from installing a second one as a peer. TanStack Query's build uses
  `for await`, which Frappe's default es2017 target can not compile, so hub_erp is built with `ESBUILD_TARGET=es2020`
  (every browser Frappe v16 supports runs it). Frappe installs an app's npm packages only when the app has a build script,
  so the image installs them itself (see [Install it in the ERPNext image](install.md#install-it-in-the-erpnext-image)).

**Alternative in stock.** When a part is short, the grid and the Picked tray point to an alternative that has stock, so
the order need not go on backorder. Hub Core decides nothing for the user: it never swaps a part by itself. A part's
alternatives are ERPNext's Item Alternative, as the grid's Alt rows show them (from the part to its alternative, and back
only when Two-way is ticked); every enabled alternative is offered, whatever the Filter button lists, and a disabled Item never is, also when the Filter button lists it. Stock is Available (Stock -
Reserved), in the warehouse of the stock columns. Each row (`Row.alternatives_in_stock`) carries the part's alternatives
with Available above 0, the most first, as `{item_code, item_name, stock_uom, available}`; they are read with the page's
other stock, in the same query. The rules are in `public/js/item_explorer/stock_hint.js`. There is no setting: a site
with no Item Alternative never sees a hint.

- *In the grid:* a part whose Available is below its line's quantity (1 for a part listed with no BOM line), with an
  alternative in stock, has a yellow **Out of stock: use alt** mark in the Item column (**Only 3 available: use alt** when
  it has some). A click opens the row and highlights the alternative row with the most stock, one in the part's UOM
  first. A part with enough shows nothing, and an alternative's own row has no mark.
- *In the tray:* under a pick its Available cannot fill, one line. When an alternative has the whole quantity: "Out of
  stock: alt BOLT-SS has 12 available." and **Swap to BOLT-SS**, which puts the alternative in the pick's place with
  the same quantity and an **Alt** mark; **Undo** puts the part back until the picks change again. When the alternative
  with the most has only part of it: "Out of stock: alt BOLT-SS has only 12 of 20." and **Backorder: 20**, with no
  Swap. When only alternatives in another UOM have stock (Item Alternative has no conversion): "Out of stock: alt BOLT-BX
  has 20 Box available." and **Backorder: 4**, with no Swap. When no alternative has any: "Out of stock. No alternative
  in stock." and **Backorder: 1**. An alternative in the pick's UOM comes first. An alternative that is picked already is
  not offered. A part picked from the drawing has no stock on it, so it has no hint.
- *In the bar:* a yellow "1 out of stock: use alt" counts the picks an alternative can help, and a red "1 backorder" the
  ones none can; a click opens the sheet.

**Filters** (the filter bar):

- **BOM** finds a BOM by its item code, item name, BOM number or the day it was made (`2026`, `2026-10`,
  `2026-10-15`; several words must all match). In the BOM, Compare with and the picker's BOM boxes, each choice has the
  item code and name as its title and, under it, the BOM number, Version, Created and State: `F63 Sole F63` over
  `BOM-F63-002 · v002 · 2026-10-15 · Default` (`boms.label` sends the two lines; `public/js/item_explorer/bom_choice.js`
  draws them). ERPNext's BOM has no date field, so the grid shows the **Version** (the number in ERPNext's name
  `BOM-<item>-<NNN>`; an amended BOM is `001 (amended 1)`), **Created** (the BOM's `creation` day) and **State** (Default,
  Active, Inactive, Draft or Cancelled). Each item's BOMs are listed newest Created first: Created is always right, even
  for a BOM that was renamed. Only submitted BOMs are listed.

  The label is **BOM**. It is `__("BOM", null, "Item Explorer")`, a text with the context `Item Explorer`, so a company
  app renames this box and the BOM box of the item picker's dialog with one row in its own translations file,
  `<app>/translations/en.csv` (the file of the user's language; `en` for English):

  ```
  BOM,Part List,Item Explorer
  ```

  A text with no context (`BOM` everywhere else in Desk, and the BOM pill in the grid) is not changed by that row. Run
  `bench clear-cache` after adding the row. Hub Core ships no such row.

  The page and the item picker's dialog build this box from one definition, `bomField` in
  `public/js/item_explorer/bom_choice.js`, which `item_explorer_bom_box.bundle.js` loads on every Desk page.
- **Item Group** takes the group and every group under it, so "Machines" finds every kind of machine.
- **Warehouse**: stock is counted in it and the warehouses under it. Blank: the Buying Settings stock warehouse; with
  none set, every warehouse. The note above the grid says which.
- **Text under a column heading** (Item, Item Name, and the text fields of BOM Item such as Dyaco No.): see "Filters under
  the column headings" below.
- **Compare with**: see "Compare two BOMs" below.
- **Filter** (Desk's own Filter button and its **x**, in the row of the boxes, as in a list view; on Item): the user adds a filter on any Item field, a custom field
  too, or a field of a table of Item, as in the Item list. It starts as `Disabled = No`; removing that filter lists the
  disabled items; the **x** clears every filter. The page sends the filters as `item_filters`, Frappe's `[doctype, fieldname, operator, value]` list.
  The server reads them with `shop/catalog_filters.parse`, which refuses a doctype that is not Item or a table of Item and a
  field that doctype does not have, and Frappe turns every value into a bound parameter, so no filter text is SQL. They apply
  to the Item of every row: the Item list (also its total), the lines of a BOM and of a compare, the rows under an opened
  row, and the alternatives (`items.read_matching`, `items._item_filters`). The boxes under the column headings stay; both
  apply.

With a **BOM chosen** the grid lists its lines, and under a line with a sub-BOM, that BOM's lines, at every level, with
the quantity multiplied down (as ERPNext's BOM Explorer does). Item Group and the text under the column headings keep a line
that passes, and the rows above it. With **no BOM**, it lists the Items of the Item Group and the text under Item and Item Name; an Item with a
default BOM is a *machine* and its row opens to that BOM. With nothing chosen, `get_page` lists every Item,
a page at a time, at most the site's **Max rows per call** (see "Paged rows") in one call.

**Compare two BOMs.** Choose a BOM, then a second one in **Compare with** (or press **Compare with previous version**
above the grid). The grid then shows what changed *from* the second BOM *to* the first, in the same columns, with a
**Change** column first. ERPNext's own `get_bom_diff` (the BOM Comparison Tool's call) says what differs; the grid
reads each line's values from the two BOMs themselves. A line that is the same in both BOMs is not listed. A compare is paged like any list (the user's page size, cut to
the site's **Max rows per call**; the next page comes as the user scrolls, with stock worked out for that page only). It
keeps the order below across pages, and is not sorted by a column header.

| Change | Is | Looks like |
| --- | --- | --- |
| `added` | A part only the chosen BOM has | Green row |
| `removed` | A part only the other BOM has. The row is that BOM's line, and still shows the part's stock | Red row, struck through, stock plain |
| `changed` | A part both have, with a field that differs | The cells that changed are amber and read `old → new`. Hover the Change cell for every field that changed, also the ones with no column (Amount, Rate) |

Above the grid, a chip for each kind (`+3 added`, `−1 removed`, `~2 changed`) shows only that kind; a second click shows all
again. The server counts the chips over all pages (`changes` in `get_page`), so they are right
before every page is loaded; a picked chip loads the pages that hold its kind. A note lists the fields of the BOM itself that differ (quantity, costs and so on), closed until opened. Item Group
and the text under the column headings cut the lines of a compare as they cut any lines; when they cut all of them, the grid
says that no line that passes the filters differs.

The previous version of a BOM is the same item's newest *submitted* BOM that was made before it, by its Created time (not
the number in its name; two BOMs made at the same moment go by name). When the chosen BOM changes, **Compare with** starts
over at the previous version of the new BOM. A saved **BOM** form has a **Compare with previous version** button that
opens the page this way. Limits: ERPNext matches lines on the item code, so a part listed twice in one BOM is diffed
against the last line of the other BOM that has the part (the line that changed is the one marked); and a compare reads
the two BOMs' own lines, so it does not open their sub-BOMs. Comparing needs read permission on both BOMs.

**Columns**: Item, Item Name, every BOM Item field that is **In List View** (a field a company adds to BOM Item shows with
no code here; Customize Form turns one off), Qty, the company's money columns (see "Money columns" below), Item Group, UOM,
Brand, then:

| Column | Is | From ERPNext |
| --- | --- | --- |
| Stock | What is on the shelf | Bin `actual_qty` |
| Reserved | Customer Sales Orders not yet delivered | Bin `reserved_qty`: submitted orders, not on hold or closed, undelivered quantity |
| Backorder | Customer orders that stock on hand cannot fill now | `max(0, Reserved - Stock)` |
| Available | Stock not promised to a customer; negative when short | `Stock - Reserved` |
| On Order | Ordered from suppliers, not yet received | Bin `ordered_qty`: submitted Purchase Orders; drafts and Material Requests are not counted |

All are summed over the warehouse and the warehouses under it. **Attachments** shows the files attached to the Item, and
its image when it is not one of them, the way a Monday CRM File column does: a small picture for each image and a small
icon with the extension for any other file, up to three, then `+N` for the rest. The small picture is the File's
`thumbnail_url`, made when the picture is attached (see [Item picture thumbnails](#item-picture-thumbnails)); a picture that has none yet shows the
icon, and the grid never loads the full picture. A click on a picture, another file or `+N` opens a viewer over the page
(`FileViewer.vue`) with arrows (and the left and right keys) through all the Item's files, Escape to close; pictures show
large, other files show the name with Open and Download. The viewer opens on the row's files at once and swaps in the whole
list from the whitelisted call `get_files(item_code)`, which needs read permission on the Item. The server sends the first
three files of each row (`attachments`: `url`, `name`, `image`, `src`) and how many there are in all
(`attachment_count`). A row has no Status, Alternatives or BOM column: a machine row carries a **BOM** mark and an
alternative an **Alt** mark in the Item column, and an arrow opens a row that has a sub-BOM or alternatives.

## Item picture thumbnails

`item_explorer/thumbnails.py`. The File hook `after_insert` asks for the **merged job** (see [Merged jobs](merged-jobs.md);
short queue, after the commit, so an upload never waits) for a raster picture (not SVG) attached to an Item, including the Item's own image. The job reads the
bytes, shrinks them to fit 128 px (JPEG, or PNG when the picture has see-through parts), writes `<hash>_small.jpg` (or
`.png`; the hash is of the File's id) and sets `File.thumbnail_url`. The small file has the same scope as the original.

- **S3.** Frappe's `make_thumbnail` cannot read a `/s3/` picture, so the job reads the bytes with the S3 app's
  `S3Client().download_as_stream`. It does not use `File.get_content`, which turns bytes that decode as text into a string.
- **Public pictures.** The small file is `public/files/<hash>_small.jpg`, as Frappe's own `File.make_thumbnail` does, not in
  S3: `/files/...` is served by the web server with no redirect and no presigned link, which is the point of a grid
  thumbnail. Frappe deletes it with the File.
- **Private pictures** (`is_private`, `/private/files/...` or a private S3 key). The small file is
  `private/files/<hash>_small.jpg`. Frappe serves `/private/files/` only for a File with that exact `file_url`, so
  `thumbnail_url` is `/api/method/hub_erp.item_explorer.api.get_thumbnail?file=<File>`. That call refuses Guest and any user
  who may not read the File, and sends the small file to the others (the grid's `<img>` sends the session cookie). The
  File hook `on_trash` deletes the small file, which Frappe's own delete cannot find.
- **A File that turns private or public.** The File hook `on_update` deletes the small file in the old scope, clears
  `thumbnail_url` and queues the job again, so the small file is made in the new scope. It does the same for the
  Item pictures with the same `content_hash`: Frappe moves them with the File, with no hook of their own.
- The site's volume must be shared by the web and worker containers (it is in frappe_docker).
- A burst of uploads shares one running job and one waiting job. A picture whose small version fails 3 times goes to the
  Error Log. If the job queue Redis loses its list, a picture that has no small version shows full size until the picture
  is added again.
- `make_thumbnail(file_name, force=False)` is plain, so a script can call it for pictures that were attached before.
  Nothing in the app does that on its own.

The BOM Item fields **Rate** and **Amount** have no column in the generic grid: a BOM line's rate is not a part's price.
A company that wants prices adds money columns.

**Money columns.** **Item Explorer Settings** has a table, **Money columns**: each row is a **Column** (the heading), a
**Price from**, for a Price List the **Price List**, and **Roles** (optional, one role per line). The grid shows the columns right after Qty, on every row: the top
rows, the lines of a BOM, the lines under an opened row, and alternatives. With no rows there is no money column (the
generic grid has none).

| Price from | The value of a part |
| --- | --- |
| Price List | The part's **Item Price** in that Price List: for no one Customer or Supplier or Batch, in the part's stock UOM (or with no UOM), valid today. When two are valid, the one with the later *Valid From* wins. The column is in the Price List's currency. A part with no such price is blank |
| Valuation Rate | The part's stock valuation rate from its **Bins** in the warehouse the stock columns count (the chosen warehouse and the warehouses under it, else every warehouse), weighted by each Bin's actual qty. With no stock (the actual qty adds up to 0) it is the plain average of the Bins' valuation rates. No Bin, or 0, is blank. The Item's own Valuation Rate field is not read. The column is in the site's default currency |

Who sees a money column:

- **Roles set:** only a user with one of those roles (and who may open the grid: read on BOM and Item). The role decides,
  not read permission on Item Price or Bin, so a Price List column's prices are read with `frappe.get_all` (User
  Permissions do not cut them). A user with read permission on Item Price but none of the roles does not see it. Saving
  the settings refuses a line that is not a Role.
- **No Roles:** a user who may read what it shows: a Price List column needs read permission on **Item Price**, and the
  prices are read with `frappe.get_list`, so User Permissions (on the Price List, the Item) cut them too; a Valuation Rate
  column needs read permission on **Bin**.

The server decides it: a column the user may not see is not in `get_columns`, is never read, and the rows carry no value
for it. Example: Cost with Roles *Purchase Manager* and *Stock Manager*, Dealer and Retail with Roles set to every role
that opens the page, so a user with no read on Item Price still sees them. A company sets the rows in its own setup (SpiritAI sets Cost,
Dealer and Retail); a row's column id is `price_<row name>`, which the settings row keeps when rows are added or removed.

**Filters under the column headings.** A box under the heading of **Item**, **Item Name** and each **text field of BOM
Item** that has a column (Data, Select, Small Text, Text, Long Text and Read Only fields, such as a company's Dyaco No.:
no name of a company's field is in this app) filters the grid. The server does it (the call sends `filters.columns`,
`{column: text}`, a moment after the last key): a row stays when its value has the text in it, whatever the case, and a row
must pass every box. Item and Item Name find the text through the Item rule's index (ERPNext's Item Search Index, see
[Search](search.md#items)): they filter nothing until the third character, and read the Item table for the text when the index cannot answer. The Item box also finds a template or a disabled Item by the start of its code, which the index leaves out. Item and Item Name filter the plain list of Items too; a BOM Item field has a value only on the lines
of a BOM, so with text under it and no BOM chosen the grid says to choose a BOM. With a BOM, the matching lines come with
the lines above them, as with Item Group. A name in `filters.columns` that is not one of those columns is ignored.

**Rows under a row.** A row that can open sends no rows below it; `get_children(node, filters)` returns the rows under a node: a machine's default BOM lines,
or a line's sub-BOM lines, then the part's alternatives. A node the user opens shows everything under it: Item Group
and the text under the column headings choose the top rows only. When a BOM is chosen with one of those filters,
the page sends every level, so a part deep in a sub-BOM is found with the lines above it. Each row has a stable `key` (`item:<item>`,
`bom:<BOM>/line:<BOM Item>`, `alt:<parent key>/<item>`), a `kind` (`machine`, `item`, `line`, `alternative`,
`placeholder`), an `indent` and a `parent_key`.

**Paged rows.** `get_page(filters, start, page_length, sort_by, sort_order)` is the call of a grid that loads more
rows as the user scrolls, and keeps what it has loaded. It answers `{rows, total, next_start, expanded, header, changes, max_page_length}`
(`header` and `changes` are for a compare, see "Compare two BOMs"):

- **No BOM, nothing else chosen:** every Item the user may read (the Filter button applies), a generic item search. The Item
  Group and the text under Item and Item Name narrow it. Text under the heading of a BOM Item field needs a BOM, so with
  one and no BOM the page is empty. The Items
  are read with `frappe.get_list`, so User Permissions and the Item's role permissions cut both the rows and `total`.
  An Item with a default BOM is a *machine*.
- **A BOM chosen:** the BOM's own lines. With an Item Group or text under a column heading, each top line comes with
  the matching lines under it (`expanded` is true); `total` and `next_start` count top lines. A row
  with matching lines under it in such a page has its sub-BOM open, so it opens only to the alternatives of its part:
  its `has_children` is true only for a part with alternatives, and `alternatives_only` is true. Send that to
  `get_children`. A row with no lines under it in the page opens as in any other page.
- `start` is where the page begins, `total` is how many top rows match in all pages, and `next_start` is where the next
  page begins (None on the last page: the client has no "load more" to ask).
- `page_length` is the user's page size. It is cut to the site's limit, and `max_page_length` says what that is. No
  `page_length` asks for the limit.
- Every row has `has_children`: true for a machine, a line with a sub-BOM, and a part with alternatives, so the client
  shows an arrow with no "Loading..." row. `get_children(node, filters, alternatives_only)` returns the rows under such a
  row (it still sends "Loading..." rows under rows that can open). With `alternatives_only` (the row says so) it returns
  the alternatives only, because the part's sub-BOM is open in the page already.

`get_page` also answers `stock_warehouse`: the warehouse the stock columns count in, blank for every warehouse.
`get_columns()` answers the grid's columns (`filterable` marks the ones with a box under the heading; `currency` is a money column's currency), with the Change column of a compare first; the grid shows Change only in a
compare.

Stock (Stock, Reserved, Backorder, Available, On Order, and each part's alternatives in stock), Attachments, the money columns and the default BOM are worked out for
the rows of the page only, with one query of each kind. That is why **the server sorts only by a column of the Item
itself**: Item (`item_code`), Item Name (`item_name`), Item Group (`item_group`), Brand (`brand`) and UOM
(`stock_uom`). Sorting by a stock column or a count would mean working it out for every Item first, which is what
paging avoids. `sort_by` is checked against that list, never put in the query as text; any other column is refused
(`sort_order` is `asc` or `desc`). A client sorts those other columns only among the rows it has loaded, or turns their
sort off. With no `sort_by` the Items come by code and the lines of a BOM in the BOM's own order; with a BOM, `sort_by`
sorts the top lines on the server too.

**Item Explorer Settings** (a Single, System Manager): **Max rows per call**, default 2000. No call sends more rows than
that. There is no fixed row cap in the code. Each user's own page size is a user setting that the page stores; it can not go
above this limit. The table **Money columns** adds columns (see "Money columns").

**Access.** Each call needs read permission on BOM and Item, and on the chosen BOM; the page is for the roles in its
record (Stock, Purchase and Manufacturing users and managers, and System Manager).

**Checking it on a site.** `item_explorer/__tests__/test_live.py` makes Items, stock, a part-delivered Sales Order, Purchase
Orders, BOMs, an amended BOM and three versions of one BOM to compare, on a real ERPNext site and checks the numbers worked out by hand. It is skipped where Frappe is
not installed. On a test site (`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`, then
`bench --site erp run-tests --module hub_erp.item_explorer.__tests__.test_live`.
