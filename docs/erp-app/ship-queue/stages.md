# Ship queue: stages

**Fulfillment points.** Each line of a Sales Order goes to a fulfillment point, and each point has its own tabs (see
[Fulfillment points](../fulfillment-points.md)). The stage below is worked out for each point's lines of the order; a
Partner point shows **With partner** where this table says Ready or Picking, and a Pickup point shows **Ready for
pickup** for a packed pick sheet where this table says Picking, and **Collected** where it says Shipped (see **Hand
over** below). Every site has the point "Ship queue", and an order whose lines are all on one point is staged exactly as
this page says.

**The stages** (`shipping/stage.py`). Nobody sets a stage by hand; the hooks work it out again whenever what it reads
changes (`shipping/orders.py`). First match wins:

| Stage | Rule |
| --- | --- |
| (none) | Not submitted, Closed or Cancelled, or nothing left to ship (only non-stock lines) |
| On hold | the ERP's status On Hold: a person uses Status > Hold, and Status > Resume |
| Shipped | Every line delivered (`per_delivered` 100) |
| Awaiting payment | The customer must pay first and has not paid yet (see **Awaiting payment** below) |
| Picking | A draft Delivery Note has a line of the order |
| Ready | Every stock line still to ship is reserved (`stock_reserved_qty`). With "Allow part shipments", one reserved line is enough |
| Back ordered | The rest |

A person's other call is **Ship Priority** (`ship_priority`, a check that can change after submit): the order goes first
in its stage. In every stage the queue lists Ship Priority orders, then the oldest Delivery Date.

The stage is a stored, read-only field (`ship_stage`), because a list cannot filter for it: a filter on a child table
matches when *any* line matches, never when *every* line is reserved, and a draft Delivery Note is another DocType.
The sort key is the hidden `ship_queue_order`, since a list sorts by one field.

**Awaiting payment.** An order the customer must pay first does not reach Ready or Back ordered until it is paid, so it
cannot be picked or shipped by mistake. The amount due is the order's Rounded Total, or its Grand Total when rounding is
off. An order needs **no** payment first when that amount is 0 (all warranty) or it has a **Payment Terms Template** (a
credit-terms customer ships first and pays the invoice). Any other order is paid when the ERP's **Advance Payment
Status** is Fully Paid, **or** its **Advance Paid** covers the amount due, **or** its submitted Sales Invoices (returns
left out) cover the amount due and have nothing outstanding. It stays in Awaiting payment while it is unpaid or part
paid. These ways to pay release it:

- The pay link: **Create > Payment Request** on the Sales Order. When the customer pays, the ERP records the payment and
  the order's Advance Payment Status becomes Fully Paid.
- A card taken by phone: enter it as a **Payment Entry** against the order (Create > Payment). The ERP adds it to Advance
  Paid and leaves Advance Payment Status as it was, which is why Advance Paid counts too.
- A payment taken on the order's **Sales Invoice** (a Payment Entry or a Payment Request against the invoice), once the
  invoices are paid in full.

The stage is worked out again when a Payment Request or a Payment Entry (against the order or its invoice) or a Sales
Invoice of the order is saved, submitted or cancelled
(`shipping/orders.py`), so the order moves on by itself, to Ready or Back ordered, with no button. A cancelled
payment puts it back. An order already On hold or Shipped keeps that stage. There is no setting for this and no
new button: the rule is `awaiting_payment` in `shipping/stage.py`. While the order is unpaid, a Delivery Note for it
cannot be saved or submitted, however it was made (Print pick sheets, Ship items, or the ERP's Create > Delivery Note),
and neither can a Sales Invoice for it with **Update Stock** ticked, which ships the stock too: the `validate` hook
(`shipping/payment_hold.py`) refuses it with "The customer must pay before ... ships". A return is not held, and an
invoice without Update Stock ships nothing, so it is not held either. The Warranty Claim order's **Ship items** button is hidden while the order is Awaiting payment.
"Print pick sheets" never makes a pick sheet for an order in Awaiting payment, and "Reserve stock" and the automatic reserve skip it, as they skip any order
that is not Back ordered. Once it is paid and in Back ordered, use Reserve stock as before.
