# Retiring a part

A retiring part is one the company still sells but no longer buys. ERPNext has the switch built in: untick
**Allow Purchase** (`is_purchase_item`) on the Item. Hub Core adds no field for it.

**How to retire a part**

1. Receive and bill the open Purchase Orders for the part first (see "Open orders" below).
2. Open the Item and untick **Allow Purchase**. Leave **Allow Sales** on, **Disabled** off, and **End of Life**
   as it is.
3. Save. If a Purchase Order for the part is still open, the form lists it in a warning. The save still goes
   through.

**What each built-in does**

| On the Item | Sales Order | Purchase Order, Supplier Quotation, Purchase Receipt, Purchase Invoice | Usage and ordering jobs |
| --- | --- | --- | --- |
| **Allow Purchase** off | allowed, up to the free stock (below) | refused by ERPNext | the ordering job leaves the part out; the usage job still works out its usage, and, in the reorder mode "From usage", deletes the Item Reorder rows it keeps for it |
| **Disabled** on | refused by ERPNext | refused | both jobs leave the part out |
| **End of Life** today or earlier | refused by ERPNext | refused | both jobs leave the part out |
| **Allow Sales** off | refused by ERPNext | allowed | no change |

Only Allow Purchase off keeps the part for sale. Disabled and End of Life are for a part that is gone for
good: they stop the sale too.

**What Hub Core adds**

- *The ordering job* (see [Ordering](ordering.md#ordering)) leaves out a part with Allow Purchase off and a part past its End of
  Life. ERPNext's Material Request accepts the first and rejects the second, and its Purchase Order rejects
  both; before this, one such part made the whole Supplier Group's draft run roll back.
- *The usage job* (see [Usage](usage.md#usage)), in the reorder mode "From usage", deletes the Purchase row it keeps in the Item's Auto re-order table for a part
  with Allow Purchase off, since ERPNext's own automatic reorder does not read the switch. It leaves a part
  past its End of Life alone. A row of another request type, or for a warehouse outside the stock warehouse,
  is not the job's and stays.
- *The Item form* warns when Allow Purchase is turned off for a part that is on a draft Purchase Order, or on a
  submitted one that is still to receive, to bill, or on hold. The warning names the orders (the first 20) and
  does not block the save.
- *The Sales Order* refuses a line for a retiring part whose quantity is more than the free stock in the
  line's own warehouse: the Bin's `actual_qty` - `reserved_qty` (what other Sales Orders have not delivered).
  The message names the part, the rows, the quantity ordered and the quantity available. The lines of one
  part in one warehouse are added up. It is checked when the order is saved and when it is submitted, so a
  part with 10 on hand and 4 reserved takes 6 more, and a seventh is refused. ERPNext's "Update Items" on a
  submitted order is checked too: the order may hold what it already reserves (its undelivered quantity) plus
  the free stock, so a raised line or a new row past that is refused, and a lowered or unchanged line passes.
  A Product Bundle line is no stock item, but the parts ERPNext packs for it (the order's Packed Items) take
  stock like a line of their own. So a retiring part packed in a bundle is checked the same way, with the
  bundle's quantity times the part's quantity in it, and together with the order's other lines of the part,
  direct or in another bundle. The message then says that some of the rows are Product Bundles that pack the
  part, and the row is the bundle's. The parts of other orders' Product Bundles are counted in what they
  reserve. All of it holds on save and submit and on Update Items alike.
  Not checked: an order for a part that is not a stock item, a line with no warehouse, a line or bundle line a
  supplier delivers, and a bundle part with no warehouse.

**Open orders.** ERPNext's Allow Purchase check also stops the Purchase Receipt and the Purchase Invoice of a
Purchase Order placed before, and the submit of a draft, because the part is no longer a purchase item. So
retire a part only after its open orders are received and billed. If the part is on one by mistake, turn Allow
Purchase on again, finish the order, and retire the part again.

**When it was retired.** The Item keeps a Version history (Item has Track Changes on). The Version that changes
Allow Purchase from 1 to 0 shows who unticked it and when. It is in the Item's timeline, and in the Version list.
