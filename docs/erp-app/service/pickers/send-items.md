# Send items and Pick items

**Send items** (`issue.js`, `send_items.py`, `item_explorer.bundle.js`). A saved Issue that is not Closed has a **Send items** button. It
opens the **Item Explorer in a dialog**: the grid with its filter boxes, the Picked tray, and, when the model has an Exploded View, the
Drawing pane beside the grid. A **View** box (**List** or **List + Drawing**) shows only when the BOM has a drawing; the dialog opens with
the drawing unless the user last chose the list, and remembers the choice (the page's user settings, `item-explorer`, `picker_view`).
More than one drawing adds a **Drawing** box. The dialog opens on the default BOM of the case's serial's model
(`send_items.picker_filters`; with no BOM the grid lists every Item), and the BOM box changes it. As on the page, a machine
row's drawing icon chooses that machine's BOM and opens its drawing.

- Under each picked item the tray says **covered · $0.00** or **charged · $12.00**, and under the grid the dialog says "Warranty cost
  ... · Customer pays ...". The server prices the lines as the Sales Order will (`send_items.quote`: the ERP prices the lines, a covered line
  is free, the warranty's cost is the stock cost). An item is covered when the unit's coverage covers it, by the item's Warranty
  Component, else Support Settings' Component for Unlisted Parts (`warranty_gate.covered_items`), on the Issue Date of the Issue's open claim, or today when it has none.
  A quote needs the right to read a Warranty Claim.
- **Create claim and order** (`send_items.send(issue, items)`) makes the Issue's Warranty Claim with the picked items (the Issue's open
  claim takes them when there is one) and a draft Sales Order for the claim's items that no live order holds
  (`billing.make_sales_order`), in one transaction. Nothing is submitted: the form opens on the order, and a person submits it. Shipping
  stays the warehouse's Delivery Note (see [Service: parts and billing](../parts-and-billing.md#service-parts-and-billing)). A Closed Issue, an Issue with no customer and an item with a
  quantity of 0 or less are refused.
- A quote saves nothing.

**Pick items** on a Warranty Claim: the Items table has the same dialog with the button **Add to Items**. The picks go into the table
through `hub_erp.item_explorer.add_to_table` (`uom_field: null`: the table has no UOM), each row starting Covered as the unit's coverage on
the claim's Issue Date covers its Item, and the tray prices them the same way. A Closed or Cancelled claim takes none.
