# Apply a supplier's PI

A supplier's PI is an ERPNext **Supplier Quotation** (see [Supplier PI](supplier-pi.md#supplier-pi)). The
check writes, on each line, `result`, `po_qty` and `list_rate`; a person chooses a `decision` for the lines
that need one; the quotation's `purchase_order` names the draft PO it is for. The **Apply** button
(`public/js/supplier_quotation_apply.js`; `purchasing/pi_apply.py`) then settles the PO. It needs the PI
number (the quotation's `quotation_number`), a draft PO of the same supplier, and the user's write right on the PO. The Supplier
Quotation may be a draft or submitted, and Apply does not change it.

Apply refuses while any line's `decision` is **Ask supplier**, and nothing is written. Otherwise each line
gets one of these (`purchasing/pi_decisions.py`). Apply needs each item on one line of the PO and one line
of the PI. ERPNext refuses an item twice in one document only while Buying Settings' "Allow Item to be added
multiple times in a transaction" (`allow_multiple_items`) is off. ERPNext's setup wizard turns that setting
on, so a user may put one part on two lines. When an item is on two lines of the PO or of the PI, Apply
refuses and names the item, before it writes anything. Merge the lines into one, then apply again.

| Line | Result and decision | Apply does |
| --- | --- | --- |
| Taken | `Match` or `Price within tolerance`, no decision | Records the price, sets the PO line's rate, points the PO line to the PI line. The quantity is not touched |
| Accepted | Decision `Accept` | The same, and sets the PO line's quantity to the PI's |
| Added | `Not on PO` and `Add to PO` | Adds a PO line (item, unit, quantity, rate, the PO's required-by date) and does the same |
| Removed | `Missing on PI` and `Remove from PO` | Removes the item's PO line |
| Open | Anything else (for example `Price over tolerance` with no decision) | Leaves the line and its PO line as they are, and the PO line not pointed to the PI |

A PI line must be in the unit of its PO line, else Apply refuses and names both units: Apply converts
no quantity or price.

**Prices.** A price is never overwritten: each accepted price is a new **Item Price** row on the supplier's
price list (the supplier's Default Price List, else Buying Settings' buying price list, the one the check
reads), for the item, the line's UOM and the supplier, with `valid_from` = the PI's `transaction_date`.
The supplier's row that was in force on that date gets `valid_upto` = the day before, saved as a document, so
ERPNext keeps a Version. ERPNext's lookup takes the newest row valid on the date, so a date before the PI finds
the old price and a date from the PI on finds the new one. A price that is the one in force already writes
nothing, so pressing Apply again is safe. A different price on a day that already has one is refused. A PI
dated before a later price ends its own row the day before that price starts. The price list must be an enabled
buying list in the PI's currency, else Apply refuses. ERPNext's `before_save` puts the supplier in an Item
Price's `reference`, so the PI goes in `note` ("PI <number> (<quotation>)"). Stock Settings'
`update_existing_price_list_rate` is left as it is.

**The PO.** Apply writes the PI's number and date in the PO's `order_confirmation_no` and
`order_confirmation_date`, and the quotation and its line in each settled PO line's `supplier_quotation` and
`supplier_quotation_item`. ERPNext checks those links when the PO is saved (same supplier, currency, item,
UOM and conversion factor). When no line is open and every PO line has a PI line,
Apply submits the PO: **Confirmed**. Otherwise it saves the draft, and the message names the items still to
decide; decide, then press Apply again. It all runs in one request, so a refusal leaves nothing behind.
