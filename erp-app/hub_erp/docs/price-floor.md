# Price floor

A price floor says: this item may not be sold for less than its price on that price list. The usual use is a
dealer list. Staff may type any price, or pick Retail or Dealer from a drop-down on the line, but not a price
under the dealer price.

Hub Core does it with one field on ERPNext's **Price List**: a **Floor Price List**. It adds no new DocType and
names no company and no price list: you choose the lists.

## Set it up

1. Load the floor list's prices as **Item Price** records (for example a "Dealer" list). An item with no price on
   the floor list has no floor.
2. Open each selling **Price List** that has a floor and pick its **Floor Price List**. Retail points at Dealer, and
   Dealer points at itself, so a retail order and a dealer order are both held to the dealer price. A list with no
   Floor Price List has no floor. A disabled floor list also counts as no floor, so its orders still save.
3. Optional: in **Selling Settings** set **Price Floor Override Role**. A user with that role may save a price
   below a floor. Empty: nobody may. It is one setting for the site, because who may sell below the dealer price is
   one decision for the company, as the Warranty Approver Role is.
4. Optional: use ERPNext's own **User Permission** on Price List to limit which lists a sales person may put on an
   order. An order moved to a list with no floor has no floor.

An order's price list comes from ERPNext as it always did: the Customer's Default Price List, then the Customer
Group's. A web shop cart gets it the same way. So each buyer is held to the floor of their own list.

## What is checked

On every save and on submit of a **Sales Order** and a **Quotation**, each line's **net rate** is compared with the
item's price on the floor list of the order's price list. The net rate is the price of one unit after the line's discount and the order's
discount, so a typed Rate, a line discount and a discount on the whole order are all held to the floor.

- The floor price is read the way ERPNext reads an Item Price for the order: the line's unit (or the stock unit
  times the conversion factor), valid on the order's date, for the customer or for anyone, the template's price
  for a variant, and the list's currency changed to the order's. It does not write an Item Price.
- A message names every line that is too low, in one message: the row, the item, the price, the floor and the list. A Quotation line and a Sales Order line are held the same.
- A **web shop** cart (a Quotation with Order Type Shopping Cart) and the Sales Order the shop makes from it are held
  to the floor too. A shopper gets the retail list, and a dealer customer the dealer list, through ERPNext's own
  price list choice, so only a discount or coupon that takes the price under the floor is stopped. The shopper's
  message names only the item and says to contact us: it never shows the floor price or the list.
- **Update Items** on a submitted Sales Order is checked for the lines it adds or reprices, so it is not a way
  around the floor. A line left as it was is not checked again, so a person without the override role can still
  change the delivery date of an order that a manager priced lower.

Left alone: a return, a line that is free under the warranty (`Given Under Warranty`, which the warranty gate owns),
a free item of a Pricing Rule, a line with no item, an item with no price on the floor list, an order on a price
list with no floor, and a user with the override role.

A **Sales Invoice** and a **Delivery Note** are not checked. They copy the order's rate. A manager with the override
role may have set that rate below the floor, and the person who ships or bills may not have the role, so the check
there would stop an order a manager has approved. For the same reason a person without the role cannot save a Sales
Order made from a Quotation that a manager priced below the floor: the manager saves the order.

## Pricing Rules

The check does not read Pricing Rules, so it does not matter which rule ERPNext applied to a line, whether it was
chosen by Priority or with Apply Multiple Pricing Rules, or whether **Ignore Pricing Rule** is ticked on the order. A
discount rule that takes a line under the floor is stopped on save like a typed price.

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
| `price_floor/custom_fields.py` | The Price List field `floor_price_list`, the Selling Settings field `price_floor_override_role`, and `quick_price_list` on both item tables; made on every install and migrate (`apply.py`) |
| `price_floor/check.py` | The `validate` hook of Sales Order and Quotation, and `before_update_after_submit` of Sales Order |
| `price_floor/floor_list.py` | The floor list of an order's price list, or none when it has none or it is disabled |
| `price_floor/list_price.py` | A list's price for a line (ERPNext's `get_price_list_rate`) and the whitelisted `line_price` the Quick Price calls |
| `public/js/price_floor.js` | The Quick Price on the Sales Order and Quotation forms |

The live test `price_floor/__tests__/test_live_price_floor.py` runs on a site
(`bench --site <site> run-tests --module hub_erp.price_floor.__tests__.test_live_price_floor`).
