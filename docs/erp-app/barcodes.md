# Barcodes

The ERP's scan field (Scan Mode in a Pick List, or the barcode box of a Stock Entry or Delivery Note) finds an
Item Barcode, a Serial No or a Batch. It never finds a plain item code. A bin is a Warehouse, and only a form with a
Last Scanned Warehouse field (a Delivery Note, a Stock Entry) takes a bin scan; a Pick List does not, so a bin scan
there gives "Cannot find Item with this Barcode". A part needs an Item Barcode row. (On a Pick List for a delivery in
Scan Mode, Hub Core's Scan Part box takes the place of the ERP's and finds a typed part number too; see
[Ship queue](ship-queue/index.md).) `apply_barcodes` runs on every
install and migrate of a site with the ERP, and a second run saves nothing. It makes:

- Stock Settings `barcode_from_item_code`, a checkbox, **off**. Turn it on (Stock Settings, Item Defaults) and the
  Item `before_validate` hook gives a stock Item that has no barcode one Item Barcode equal to its item code, when
  it is saved. It leaves alone an Item that is not a stock Item, a template (Has Variants), and an Item that
  has a barcode already. If another Item already holds that code as its barcode, the save goes on with no new row,
  since the ERP refuses a barcode two Items share. The row has a blank Barcode Type. The ERP checks a code only
  when it has a type, and its types (EAN, UPC and so on) are number formats, which an item code does not follow.
  Turning the setting on later changes no Item until it is saved again; an Item made before can be filled once
  with a script (it is not part of this app).
  A renamed Item keeps its old Item Barcode row; add a row for the new code by hand.
- The Print Formats **Part Label** (Item: the item code as a Code 128 barcode, then the code and the item name) and
  **Bin Label** (Warehouse: the warehouse name as a Code 128 barcode, then the name). They use the same
  `<svg data-barcode-value>` tag as the framework's Barcode field, so the framework's print page draws them. They are made
  once, when missing: after the first run a site default `hub_erp_barcode_labels_made` records it, and a format a
  user edited, renamed or deleted is not touched or made again.

**Print many labels at once.** Open the Item list (or the Warehouse list), tick the rows, then Actions > Print.
Pick **Part Label** (or **Bin Label**) in "Print Format". Each row is one page, so a label printer prints one
label per row. Above 25 rows, tick "Background Print". Set the page size in Print Settings, or edit the
Print Format's CSS, to match the label stock.
