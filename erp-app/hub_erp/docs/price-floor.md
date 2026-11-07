# Price floor

A price floor says: this item may not be sold for less than its price on that price list. The usual use is a
dealer list. Staff may type any price, or pick Retail or Dealer from a drop-down on the line, but not a price
under the dealer price.

Hub Core does it on top of ERPNext's **Pricing Rule**. It adds no new DocType and names no company and no price
list: you choose the list in the rule.

## Set it up

1. Load the floor list's prices as **Item Price** records (for example a "Dealer" list). An item with no price on
   the floor list has no floor.
2. Make a **Pricing Rule** for the items (Apply On Item Code, Item Group or Brand), with the party, dates and
   quantities that fit. In the **Advanced Settings** tab tick **Validate Applied Rule**. That makes the rule keep
   the price. The section **Price floor** shows.
3. Pick the **Floor Price List**. **Block below floor** is on: a line below the floor cannot be saved. Untick it
   and the person is only warned.
4. Optional: in **Selling Settings** set **Price Floor Override Role**. A user with that role may save a price
   below a floor. Empty: nobody may. It is one setting for the site and not a field on each rule, because who may
   sell below the dealer price is one decision for the company, as the Warranty Approver Role is.

A floor rule keeps the price (Validate Applied Rule), so it never changes a line. Save is refused for a rule with
a Floor Price List and Validate Applied Rule off.

## What is checked

On every save and on submit of a **Sales Order** and a **Quotation**, each line's **net rate** is compared with the
item's price on the floor list. The net rate is the price of one unit after the line's discount and the order's
discount, so a typed Rate, a line discount and a discount on the whole order are all held to the floor.

- The floor price is read the way ERPNext reads an Item Price for the order: the line's unit (or the stock unit
  times the conversion factor), valid on the order's date, for the customer or for anyone, the template's price
  for a variant, and the list's currency changed to the order's. It does not write an Item Price.
- A message names every line that is too low, in one message: the row, the item, the price, the floor, the list and
  the rule. A Quotation line and a Sales Order line are held the same.
- A **web shop** cart (a Quotation with Order Type Shopping Cart) and the Sales Order the shop makes from it are held
  to the floor too. A shopper gets the retail list, and a dealer customer the dealer list, through ERPNext's own
  price list choice, so only a discount or coupon that takes the price under the floor is stopped. The shopper's
  message names only the item and says to contact us: it never shows the floor price, the list or the rule.
- **Update Items** on a submitted Sales Order is checked for the lines it adds or reprices, so it is not a way
  around the floor. A line left as it was is not checked again, so a person without the override role can still
  change the delivery date of an order that a manager priced lower.

Left alone: a return, a line that is free under the warranty (`Given Under Warranty`, which the warranty gate owns),
a free item of a Pricing Rule, a line with no item, an item with no price on the floor list, and a user with the
override role.

A **Sales Invoice** and a **Delivery Note** are not checked. They copy the order's rate. A manager with the override
role may have set that rate below the floor, and the person who ships or bills may not have the role, so the check
there would stop an order a manager has approved. For the same reason a person without the role cannot save a Sales
Order made from a Quotation that a manager priced below the floor: the manager saves the order.

## Why the check does not read the line's Pricing Rules

ERPNext applies **one** Pricing Rule to a line, the one with the highest Priority, unless every rule that matches has
**Apply Multiple Pricing Rules**. The rules it applied are in the line's `pricing_rules` and in the order's Pricing
Rule Detail rows. A floor rule is not meant to win: it sits beside a discount rule. So the rule ERPNext recorded is
not always the floor rule:

| The rules that match the line | What ERPNext records |
| --- | --- |
| a floor rule and a discount rule, the discount with the higher Priority | the discount rule only |
| the floor rule with the higher Priority | the floor rule only, and the discount is not applied |
| both with Apply Multiple Pricing Rules | both |
| both single, with the same Priority (or none) | ERPNext refuses the save: "Multiple Price Rules exists with same criteria" |

So the check asks ERPNext's own matching for every rule the line fits (`price_floor/matching.py`): the same query
ERPNext's `get_pricing_rules` runs (item, group or brand; customer, group and territory; company; dates; price list;
warehouse; selling), the rule's own Condition, and its quantity and amount limits, one rule at a time. It then
keeps the rules that have a Floor Price List. The answer is the same whichever rule ERPNext recorded, and it does not
change when **Ignore Pricing Rule** is ticked on the order. The live test (below) holds the floor in the first three cases of the table.

**Choosing a Priority.** Give a floor rule no Priority (blank is the lowest) and give the discount rules that can
match the same item a Priority, or tick Apply Multiple Pricing Rules on all of them. A floor rule with the same
Priority as a discount rule gives ERPNext's "Multiple Price Rules" refusal above. A floor rule with a higher Priority
than the discount rule stops the discount from applying.

## The Quick Price on a line

Quotation Item and Sales Order Item have a field **Quick Price**, a drop-down of the enabled selling price lists, in
the lines' grid. Picking a list fills the line's **Rate** with the item's price on that list (`line_price`, with the
same lookup as above), so the person need not type it. Rate stays a field a person types in. When Rate stops being
the price the pick filled, the pick is cleared, so a line never says Dealer next to a price that is not the Dealer
price. A list with no price for the item tells the person so and clears the pick.

The Quick Price does not enforce the floor. Saving does.

## Where the code is

| File | Does |
| --- | --- |
| `price_floor/custom_fields.py` | The Pricing Rule fields `floor_price_list` and `block_below_floor`, the Selling Settings field `price_floor_override_role`, and `quick_price_list` on both item tables; made on every install and migrate (`apply.py`) |
| `price_floor/check.py` | The `validate` hook of Sales Order and Quotation, and `before_update_after_submit` of Sales Order |
| `price_floor/matching.py` | The floor rules ERPNext's matching finds for a line |
| `price_floor/list_price.py` | A list's price for a line (ERPNext's `get_price_list_rate`) and the whitelisted `line_price` the Quick Price calls |
| `price_floor/rule.py` | The comparison of a rate with the floors, with no Frappe in it |
| `price_floor/pricing_rule.py` | The Pricing Rule `validate` hook: a floor needs Validate Applied Rule |
| `public/js/price_floor.js` | The Quick Price on the Sales Order and Quotation forms |

`matching.py` calls `_get_pricing_rules`, a function of ERPNext's `pricing_rule/utils.py` that has no public name.
The version of ERPNext is pinned by the ops kit, and the live test `price_floor/__tests__/test_live_price_floor.py`
(run on a site: `bench --site <site> run-tests --module hub_erp.price_floor.__tests__.test_live_price_floor`)
catches a change to it.
