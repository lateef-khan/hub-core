# Fulfillment points

A **fulfillment point** is one kind of outbound work, with its own queue. Each line of a Sales Order goes to one point,
and each point has its own tabs in the Sales Order list. The model is the one Odoo, SAP SD, Medusa, Saleor and Magento
share: a point is Odoo's operation type or SAP's shipping point, the queue is "the open work of point P in stage S", and
it comes from configuration. There is no shared queue that hides orders: an order that a partner ships is in the
partner's point, from the start.

| Type | Who does the work | Stages (`shipping/stage.py`) |
| --- | --- | --- |
| Ship | We pick, pack and send | Awaiting payment, Back ordered, On hold, Picking, Ready, Shipped |
| Partner | A partner ships with our stock and tells us when it ships | Awaiting payment, Back ordered, On hold, **With partner**, Shipped |

A Partner point's work is **With partner** where a Ship point's would be Ready or Picking: the stock is ours and held
for the order, and the partner picks it. The rest of the rules are the ship queue's (see [Ship queue](ship-queue.md)).
"Print pick sheets" makes a pick sheet only for work in Ready, so a Partner point's work never gets one. The stock
leaves when the partner's Delivery Note (made by the integration, with the tracking number) is submitted, and the work
moves to Shipped.

## The Fulfillment Point record

Stock > Setup > **Fulfillment Point**. Only a System Manager may change one, because its tabs are list layouts for
every user, which Frappe lets only a System Manager change.

| Field | What it does |
| --- | --- |
| Point Name | The name staff see. The default tab names start with it: "<name>: <stage>". It cannot be renamed |
| Fulfillment Type | Ship or Partner. It fixes the stages. Changing it puts the Tabs table back to the new type's stages and names, and works out the stage of the open orders on the point again, in a background job |
| Partner | The Supplier who does the work, on a Partner point. A label for now |
| Default | The point of a line that gets no other point. One point at most: marking one unmarks the others |
| Disabled | Takes no new lines, and its tabs go away. Lines that have it keep it. A disabled point cannot be the default |
| Scan Parts On Pick Sheets | A Ship point's one optional step. On (the default): a pick sheet from "Print pick sheets" has the part scan check, the Scan Part and Scan Tracking boxes, the Short button and auto finish. Off: the pick sheet is a plain draft Delivery Note that the packer submits |
| Tabs | One row per stage of the type: the tab's name, and **Show As Tab**. Drag the rows to order the tabs. Rows cannot be added or deleted: the stages are fixed |

Every site gets one point, **Ship queue**, of type Ship and the default, from the shipping setup that runs on every
install and migrate (`apply_shipping`), when the site has no point. Its tabs are the ship queue's six tabs. It is made
once, so a company that deletes it does not get it back.

## Which point a line gets

On each save of a Sales Order, a line with no point gets one (`shipping/fulfillment_points.py`). First match wins:

1. **The line's own point.** A person, the shop or an integration set it. It is kept, and the hook is not asked.
2. **The order's Set Fulfillment Point** (`set_fulfillment_point`), the default for its lines, as ERPNext's Set
   Source Warehouse (`set_warehouse`) is for line warehouses. Changing it on the form moves every line to it.
3. **The company hook** `hub_erp_fulfillment_point` (see [The company app's hooks](company-hooks.md)): functions
   `(sales_order, line, proposed_point)` that return a point name, or None to keep the proposal. They run in install
   order for each line still without a point; the first name wins. Hub Core ships no function and no routing
   strategy.
4. **The default point** (`proposed_point`). A site with none leaves the line with no point: it is in no tab.

The point can change after submit (staff move open work to another point, as SAP allows). A line added with ERPNext's
Update Items gets its point the same way. A line that gets a new point must name one that exists and is not disabled.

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
can be Ready while its "Partner ships" lines are With partner. An order whose lines all share one point has one work: its
stage, tabs, pick sheet and reserve are the ship queue's for the whole order.

The order's own **Ship Stage** (the list column and filter) is the stage of its least advanced work, in this order:
On hold, Awaiting payment, Back ordered, Ready, Picking, With partner, Shipped. On hold and Awaiting payment are the
order's (a hold or an unpaid order holds every work).

In a point's tab, **Print pick sheets** and **Reserve stock** work on that point's lines of each ticked order. With no
point filter (for example the Ship Stage filter alone) they work on each work of the order: one pick sheet for each
work in Ready, one reserve for each work that waits. The automatic reserve takes each waiting work on its own, in queue
order. With "Allow part shipments", a partly reserved Partner work (With partner) is topped up as a Ready one is.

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
- **Shipping Rule** is the delivery method, but it links to no point. Linking it is phase 2; an integration names the
  point directly and needs no rule.
- **Drop ship** (`delivered_by_supplier`) stays as ERPNext has it: the supplier ships its own stock, so it is not a point.
- **Delivery Note**, **List Filter** and **Sales Order Item** carry the work, the queue and the stage: no Hub Core record
  per order and point is needed.

Not yet: the Pickup type and its hand-over (phase 2), a point's warehouse (phase 2), the Shipping Rule's point (phase 2),
and sending work to a partner by API (phase 3).
