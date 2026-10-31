# Supplier PI

A supplier's PI (proforma invoice) lives on ERPNext's own **Supplier Quotation**; there is no PI DocType.
`quotation_number` is the PI number and `transaction_date` is the PI date. `supplier_pi/` adds four small
pieces, made on every install and migrate by `supplier_pi.apply.apply_supplier_pi` (a second run changes
nothing). It changes no ERPNext field; the one native field it opens is `supplier_part_no` (see below).

**1. The Item from the supplier part number** (`item_codes.py`, Supplier Quotation `before_validate`). A line
with a Supplier Part Number and no Item gets the one Item whose Suppliers table (Item Supplier) has that part
number for the quotation's supplier. The number is matched without regard to case or the spaces around it.
When no Item has it, or more than one does, the line stays empty and the save stops with one message that names
every such row (and, for two Items, both): ERPNext needs an Item on each line, so a person picks it in the row.

**2. `purchase_order`** (Link, Supplier Quotation, after Supplier Name). A quotation with a Purchase Order is a
PI and is checked on every save; one without is an ordinary quotation and is left alone (its lines lose any
check columns). The PO must be the quotation's supplier's. The form lists only that supplier's POs that are not
cancelled.

**3. The check columns** on Supplier Quotation Item, in a "PI check" section. The check writes the first five;
a person writes `decision` and `note`.

| Field | Is |
| --- | --- |
| `po_qty` | The PO's quantity of the item, in the line's unit. The lines of one item add up on both sides, in stock units |
| `list_rate` | The price list's rate in the PI's currency. 0: the list has no price for it |
| `change_pct` | (`rate` - `list_rate`) / `list_rate` x 100. 0 while there is no list rate |
| `result` | One of the six results below |
| `decision` | Accept, Add to PO, Remove from PO or Ask supplier. Cleared on the next check when it does not fit the result |
| `note` | Free text |

The price list is the supplier's `default_price_list`, else Buying Settings' `buying_price_list`. `list_rate` is
the rate ERPNext's own lookup (`erpnext.stock.get_item_details.get_price_list_rate_for`) gives for the line's
item and unit: the Item Price of this supplier, or of no supplier, valid on the PI date. Its price list
currency is converted the way ERPNext converts a line's price list rate. The tolerance is Buying Settings'
`pi_price_tolerance` (percent, either way). The result of a line is the first that fits:

| Result | When | Decisions |
| --- | --- | --- |
| Not on PO | The PO has no line for the item | Add to PO, Ask supplier |
| Qty differs from the PO | The quantity (in stock units, the line's item over all its lines) is not the PO's | Accept, Ask supplier |
| Price over tolerance | `change_pct` is beyond the tolerance, or there is no list rate to compare with | Accept, Ask supplier |
| Price within tolerance | `change_pct` is not 0 and inside the tolerance | none |
| Match | `change_pct` is 0 | none |
| Missing on PI | A PO item the PI has no line for: the check adds a line with quantity 0 | Remove from PO, Ask supplier |

A Missing on PI line has the PO line's item and unit, quantity 0 and rate 0. It goes away by itself once the
PI has a line for the item, and keeps its decision and note while the PI lacks it. A quotation with Missing
lines saves although ERPNext refuses a quantity of 0: `before_validate` lets those lines through (and still
refuses 0 on every other line, unless Buying Settings allows it in Supplier Quotations: ERPNext's own
`before_validate`, which runs first, reads that option into the quotation's `allow_zero_qty` flag).
A draft with a Purchase Order shows "Check again" (`public/js/supplier_quotation.js`), which saves the form
and checks it, or checks it again when nothing was changed. The "Apply" button applies the decisions to the
PO and the Item Prices (see [Apply a supplier's PI](apply-supplier-pi.md#apply-a-suppliers-pi)).

**4. Data Import.** The PI comes in with ERPNext's own Data Import of Supplier Quotation; no code reshapes
the file. Pick the columns Supplier, Company, Date, Quotation Number (the PI number), Purchase Order, and for
the lines Item Code, Supplier Part Number, Quantity and Rate. Checked on a live site:

- A line with a Supplier Part Number and an empty Item Code imports when exactly one Item has that number for
  the supplier (piece 1), and is checked on import. Any other such line fails its quotation with the message of
  piece 1 in the Data Import log, where "Export errored rows" gives the file back.
- A value in the Item Code cell that is no Item (for example the supplier's number put there) is what Data
  Import's value mapping works on: the Preview step lists it, and the person picks the Item or skips the row.
  Frappe does the mapping before any save, so it covers numbers piece 1 cannot place, such as one number on two
  Items.
- `supplier_part_no`, which ERPNext hides and makes read-only on a line, is shown and made editable once so a
  person can read and type it on the form (three Property Setters on Supplier Quotation Item
  `supplier_part_no`: `hidden` 0, `read_only` 0, `in_list_view` 1). Data Import offers it either way. The site
  default `hub_erp_pi_part_no_field_opened` records it, so a later change in Customize Form stays.
- ERPNext's "Auto insert Price List Rate if missing" (Stock Settings, on by default) adds an Item Price at a
  line's rate while a Supplier Quotation is validated. For a PI that would write unchecked prices into the list
  and then match them, so `supplier_pi/no_price_insert.py` makes that one step add nothing for a Supplier
  Quotation that has a `purchase_order`, Data Import included. It wraps ERPNext's `insert_item_price` (before
  every request and background job, as the S3 fixes are installed); the setting itself is not changed, and a
  plain quotation, a Sales Order or a Purchase Order add their Item Price as before. A form asks ERPNext for a
  line's details with only the quotation's name, so for it the saved quotation is read; an unsaved new
  quotation is not yet a PI.
