# Fulfillment points

A **fulfillment point** is one kind of outbound work, with its own queue. Each line of a Sales Order goes to one point,
and each point has its own tabs in the Sales Order list. The model is the one Odoo, SAP SD, Medusa, Saleor and Magento
share: a point is Odoo's operation type or SAP's shipping point, the queue is "the open work of point P in stage S", and
it comes from configuration. There is no shared queue that hides orders: an order that a partner ships is in the
partner's point, from the start.

| Type | Who does the work | Stages (`shipping/stage.py`) |
| --- | --- | --- |
| Ship | We pick, pack and send | Awaiting payment, Back ordered, On hold, Picking, Ready, Shipped |
| Pickup | We pick and pack, the buyer collects | Awaiting payment, Back ordered, Ready, Picking, **Ready for pickup**, On hold, **Collected** |
| Partner | A partner ships with our stock and tells us when it ships | Awaiting payment, Back ordered, On hold, **With partner**, Shipped |

A Partner point's work is **With partner** where a Ship point's would be Ready or Picking: the stock is ours and held
for the order, and the partner picks it. The rest of the rules are the ship queue's (see [Ship queue](ship-queue.md)).
"Print pick sheets" makes a pick sheet only for work in Ready, so a Partner point's work never gets one. The stock
leaves when the partner's Delivery Note (made by the integration, with the tracking number) is submitted, and the work
moves to Shipped.

A Pickup point's work is **Ready for pickup** where a Ship point's would be Picking once its pick sheet is packed (every
part scanned), and **Collected** where a Ship point's is Shipped. The stages are fixed, the same for every Pickup point.
The stock leaves at **Hand over**, not when the sheet is packed: the pick sheet is a draft Delivery Note that waits, and
Hand over (the button on the note, or Actions > Hand over in the list) submits it when the buyer collects the goods. The
ship flow's auto finish never submits it, and it asks for no tracking. A buyer who never comes needs no return: the
stock was never booked out. See [Ship queue](ship-queue.md#ship-queue) for the pick sheet and the scan.

## The Fulfillment Point record

Stock > Setup > **Fulfillment Point**. Only a System Manager may change one, because its tabs are list layouts for
every user, which Frappe lets only a System Manager change.

| Field | What it does |
| --- | --- |
| Point Name | The name staff see. The default tab names start with it: "<name>: <stage>". It cannot be renamed |
| Fulfillment Type | Ship, Pickup or Partner. It fixes the stages. Changing it puts the Tabs table back to the new type's stages and names, and works out the stage of the open orders on the point again, in a background job |
| Partner | The Supplier who does the work, on a Partner point. The company hook `hub_erp_partner_send` gets the point with it, so the company's integration knows whom to send the work to (see **Sending work to a partner** below) |
| Warehouse | Where the point's stock is picked from, optional. When set, a draft Sales Order's stock lines on this point take it as their warehouse (see **A point's warehouse** below) |
| Default | The point of a line that gets no other point. One point at most: marking one unmarks the others |
| Disabled | Takes no new lines, and its tabs go away. Lines that have it keep it. A disabled point cannot be the default |
| Scan Parts On Pick Sheets | The one optional step of a Ship or Pickup point. On (the default): a pick sheet from "Print pick sheets" has the part scan check, the Scan Part and Scan Tracking boxes, the Short button and auto finish. Off: the pick sheet is a plain draft Delivery Note that the packer submits (a Pickup point's is submitted by Hand over, and with the scan off its work stays in Picking until then) |
| Tabs | One row per stage of the type: the tab's name, and **Show As Tab**. Drag the rows to order the tabs. Rows cannot be added or deleted: the stages are fixed |

Every site gets one point, **Ship queue**, of type Ship and the default, from the shipping setup that runs on every
install and migrate (`apply_shipping`), when the site has no point. Its tabs are the ship queue's six tabs. It is made
once, so a company that deletes it does not get it back.

## Which point a line gets

On each save of a Sales Order, a line with no point gets one (`shipping/fulfillment_points.py`). First match wins:

1. **The line's own point.** A person, the shop or an integration set it. It is kept, and the hook is not asked.
2. **The order's Set Fulfillment Point** (`set_fulfillment_point`), the default for its lines, as ERPNext's Set
   Source Warehouse (`set_warehouse`) is for line warehouses. Changing it on the form moves every line to it.
3. **The proposal** (`proposed_point`): the **Fulfillment Point of the order's Shipping Rule** (the delivery method the
   buyer chose), when its rule has one that is not disabled; else the **default point**. A site with neither leaves the
   line with no point: it is in no tab.
4. **The company hook** `hub_erp_fulfillment_point` (see [The company app's hooks](company-hooks.md)) may replace the
   proposal: functions `(sales_order, line, proposed_point)` that return a point name, or None to keep the proposal.
   They run in install order for each line still without a point; the first name wins. Hub Core ships no function and
   no routing strategy.

On a **draft** order, a change of the **Shipping Rule** moves the lines that still hold the old proposal (the old rule's
point, or the default point when there was no rule): they get a point again by steps 3 and 4, as a change of Set
Fulfillment Point moves the lines. A line a person set to another point stays. A submitted order does not change.

The point can change after submit (staff move open work to another point, as SAP allows). A line added with ERPNext's
Update Items gets its point the same way. A line that gets a new point must name one that exists and is not disabled.

## The delivery method: the Shipping Rule's point

A buyer picks a delivery method: "Ground", "Pick up at the store". ERPNext's **Shipping Rule** is that method (the shop's
checkout lists the rules, and the tax service reads them). Hub Core adds one field to it, **Fulfillment Point** (Link),
so "Pick up at the store" names the pickup point and the order's lines land in its queue with no other step. A rule that
names no point leaves the default point. The rule's point only proposes: a line's own point and the order's Set
Fulfillment Point come first, and the company hook may replace it. A draft order whose rule changes moves the lines
that still hold the old rule's point (or the default point) to the new one. An order that is not made through a method (an integration, staff) names the
point on its lines or its Set Fulfillment Point, and needs no rule. A Shipping Rule always adds a charge row and needs an
account, as ERPNext has it; give a free pickup rule a Fixed amount of 0.

## A point's warehouse

A point may name a **Warehouse**. On each save of a **draft** Sales Order (after the lines have their points), each
stock line takes the warehouse of its own point, so its stock is reserved and picked there (Odoo's click and collect
does the same). The order's **Set Source Warehouse** (`set_warehouse`) follows when every stock line ends in one
warehouse; with lines in two, it is left as it is. A line with no point, a point with no warehouse, a service line and a
drop ship line keep their own warehouse. A line that moves from a point with a warehouse to a point with none (for
example a draft whose Shipping Rule changes from "Store pickup" to "Ground"), and still has the old point's warehouse,
gets back the warehouse ERPNext gives a new line: the item's (or its item group's or brand's) default warehouse, else the
company's. The order's Set Source Warehouse follows the same way, and is emptied when the lines end in two warehouses
and none is in the old point's warehouse. A warehouse a person changed stays. A submitted order is not changed: its
stock is reserved where its lines say.

## The queue: an order's lines on one point

The unit of queue work is **an order's lines on one point** (a "work"). It is carried by ERPNext's own records, with no
record of Hub Core's:

- each **Sales Order Item** stores its point (`fulfillment_point`), its work's stage (`fulfillment_stage`) and its
  work's last ship date (`fulfillment_shipped_on`), worked out by `shipping/orders.py` whenever the ship queue works
  out a stage. No line field has the name of an order field: Frappe's list puts a filter into the order's filter box
  of the same name, even a filter on a line, so a line field named as an order field would filter the order instead;
- each point's **tabs** are shared List Filters on the Sales Order list, filtered on the line's point **and** the line's
  stage. Frappe joins the lines table once for both filters, so they hold on the same line, and the list shows each
  order once. "Shipped (7 days)" also filters on the line's last ship date;
- each **pick sheet** is a draft Delivery Note of the work's reserved lines only.

So an order with lines on two points is in both points' tabs, each by the stage of its own lines: its "Ship queue" lines
can be Ready while its "Partner ships" lines are With partner, or while its "Counter" lines (a Pickup point) are Ready for
pickup. Each work has its own pick sheet with only its own lines, and a Pickup work's sheet waits for Hand over while the
Ship work's is submitted by the finish. An order whose lines all share one point has one work: its stage, tabs, pick sheet
and reserve are the ship queue's for the whole order.

The order's own **Ship Stage** (the list column and filter) is the stage of its least advanced work, in this order:
On hold, Awaiting payment, Back ordered, Ready, Picking, With partner, Ready for pickup, Shipped, Collected. On hold and Awaiting payment are the
order's (a hold or an unpaid order holds every work).

In a point's tab, **Print pick sheets**, **Reserve stock** and **Hand over** work on that point's lines of each ticked order. With no
point filter (for example the Ship Stage filter alone) they work on each work of the order: one pick sheet for each
work in Ready, one reserve for each work that waits, one hand over for each work in Ready for pickup. The automatic reserve takes each waiting work on its own, in queue
order. With "Allow part shipments", a partly reserved Partner work (With partner) is topped up as a Ready one is.

## Sending work to a partner

A partner integration plugs in through the company hook **`hub_erp_partner_send`** (see
[The company app's hooks](company-hooks.md)), as a Medusa fulfillment provider gets `createFulfillment`
(`shipping/partner_send.py`). Hub Core ships no function and no partner integration: with no function, nothing is sent
and nothing changes.

```python
# The company app's hooks.py
hub_erp_partner_send = ["acme_custom.partners.send.send_to_partner"]


# acme_custom/partners/send.py
def send_to_partner(sales_order, point, lines):
	"""sales_order: the Sales Order. point: the Fulfillment Point; point.partner is the Supplier who does the work.
	lines: the order's Sales Order Item lines on that point that were not sent yet."""
```

- **When.** A Partner work is sent when its stage becomes **With partner**: the order is submitted and paid, not on hold,
  and the work's stock is reserved (with "Allow part shipments", part of it). Work that is Awaiting payment, Back
  ordered or On hold waits; it is sent when it comes to With partner. A Ship or Pickup point's work is never sent.
- **What.** One call per order and point, with only that point's lines: an order with lines on "Ship queue" and on a
  Partner point sends only the Partner lines. A drop ship line is left out, because its supplier ships it.
- **How.** The stage refresh (`orders.refresh_works`) asks for a merged job for the order (`shared/merged_jobs.py`).
  The job runs after the save commits, so the save never waits for the partner, and a function that fails never
  blocks or rolls back the order. The job calls each function in install order.
- **Sent once.** Each line stores the point it was sent to, **Sent To Partner Point** (`fulfillment_sent_to`, read
  only). The job sets it and saves it **before** it calls the functions. So a re-save, a later stage refresh (a
  payment, a hold and resume, stock reserved again), a function that fails, or a worker that dies mid-call never sends
  the same lines to the same point again. A line added later with Update Items is sent on its own, with the next
  refresh. A line moved to another Partner point is sent to that point.
- **A failure.** A function that raises goes to the **Error Log**, with the Sales Order as its reference
  ("Partner send failed for SO-… to …"). Its own writes are undone; the other functions still run. Hub Core does not
  send again: a person reads the log and acts with the partner.
- **Then.** The partner reports the tracking number, and the integration makes and submits the order's Delivery Note
  with it, so the stock leaves then and the work moves to Shipped. Cancel and change calls to the partner are not part
  of the hook.

## Tabs come from the point

Saving a point makes its tabs (`shipping/layouts.py`): one shared list layout of Sales Order per stage it shows, named
as its Tabs table says, in its order (the layout's `layout_order`). It renames and orders the tabs it made, deletes the
tab of a stage it no longer shows, and deletes all of them when it is disabled or deleted. A tab is the point's while
its filters are exactly the ones the point makes; a tab staff changed in Desk is theirs, and stays as they left it. The
point makes no tab with the name of another shared layout, so it never makes a second tab beside one staff changed.

## Built-ins checked first

- **Warehouse** is the location, but it has no type or partner, and one warehouse can need two points (we ship our
  own orders and a partner ships others from the same stock). So the point is a DocType of its own, as Odoo's
  operation type and SAP's shipping point are.
- **Shipping Rule** is the delivery method (priced, with countries, in the shop's checkout), but it linked to no point.
  It gets one custom field, **Fulfillment Point**, and no new record. An integration names the point directly and needs
  no rule.
- **Warehouse** also fills the order: a point's warehouse becomes the stock lines' warehouse through the order's own
  `set_warehouse` and line `warehouse`.
- **Delivery Note** is the pickup's fulfillment document too: submitted at hand-over, so ERPNext's own stock posting, payment
  hold and reservation clean-up apply unchanged.
- **Supplier** is the partner. The send is a company hook, as the point choice is, because ERPNext has no outbound
  fulfillment API to a third party: its only partner flow is drop ship, where the supplier ships its own stock.
- **Sales Order Item** records that a line was sent (`fulfillment_sent_to`), as it carries the line's stage. Frappe's
  **Integration Request** (a log of one outgoing call) was checked: it is one record per call, so "was this line sent to
  this point" would mean reading its data on every refresh, and the queue already reads the lines. **Error Log** holds a
  failed send, as for Hub Core's other background jobs.
- **Drop ship** (`delivered_by_supplier`) stays as ERPNext has it: the supplier ships its own stock, so it is not a point.
- **Delivery Note**, **List Filter** and **Sales Order Item** carry the work, the queue and the stage: no Hub Core record
  per order and point is needed.

Not yet: paying at pickup (the payment hold refuses a Delivery Note until the order is paid).
