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
| Point Name | The name staff see. The default tab names start with it: "<name>: <stage>". Rename it from its title in Desk (Frappe's own rename): every line, order default and Shipping Rule that holds it follows, and so do its tabs (see **Renaming a point** below). A point cannot be merged into another |
| Fulfillment Type | Ship, Pickup or Partner. It fixes the stages. Changing it puts the Tabs table back to the new type's stages and names, and works out the stage of the open orders on the point again, in a background job |
| Partner | The Supplier who does the work, on a Partner point. The company hooks `hub_erp_partner_send` and `hub_erp_partner_cancel` get the point with it, so the company's integration knows whom to send the work to (see **Sending work to a partner** below) |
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
gets back the warehouse ERPNext gives a new line: the item's (or its item group's or brand's) default warehouse, else
Stock Settings' default warehouse when it is of the order's company. The order's Set Source Warehouse follows the same
way, and is emptied when the lines end in two warehouses and none is in the old point's warehouse. A warehouse a person changed stays. A submitted order is not changed: its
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

A partner integration plugs in through two company hooks, **`hub_erp_partner_send`** and **`hub_erp_partner_cancel`**
(see [The company app's hooks](company-hooks.md)), as a Medusa fulfillment provider has `createFulfillment` and
`cancelFulfillment` (`shipping/partner_send.py`). It is for a partner that waits for us to send it the order (a 3PL).
Hub Core ships no function and no partner integration: with no send function, nothing is sent and nothing changes.

```python
# The company app's hooks.py
hub_erp_partner_send = ["acme_custom.partners.acme_3pl.send"]
hub_erp_partner_cancel = ["acme_custom.partners.acme_3pl.cancel"]


# acme_custom/partners/acme_3pl.py
from hub_erp.shipping.types.partner_refused import PartnerRefused


def send(request, sales_order, point):
	"""request: the call's Integration Request. json.loads(request.data)["lines"] holds the lines (sales_order_item,
	item_code, qty, uom). point.partner is the Supplier who does the work. Returns True when it sent the request,
	None when the partner is not ours."""
	if point.partner != "Acme 3PL":
		return None
	# Give the partner request.request_id as the order's reference: a retry then is the same order there.
	...
	return True


def cancel(request, sales_order, point):
	"""The same shape. Raise PartnerRefused("Already shipped") when the partner will not cancel."""
```

A **partner request** is some lines of one order on one Partner point under one reference (`PREQ-00001`), as Shopify
keeps a fulfillment order per request. Where it stands lasts on its lines, as long as the order: **Partner Request**
(`fulfillment_partner_request`, the reference) and **Partner Status** (`fulfillment_partner_status`) on each Sales
Order Item. Each call to the partner, a send or a cancel, is a Frappe **Integration Request**: service "Partner send" or
"Partner cancel", the reference as its Request ID, the order as its reference document, the point, partner and lines in
its Request Data, and the call's status (Queued, Completed, Failed, Cancelled), its tries, its next try and its error. A
function may keep the partner's answer in its Output. The order's **Partner** menu has **Send again** and **Cancel at
partner** for each request, and **Partner log** (the order's Integration Requests) for a user who may read them; a
failed call has **Retry** there, which does the same as Send again or Cancel at partner.

**What a person sees**

| Partner Status | Means | Integration Request | What happens next |
| --- | --- | --- | --- |
| Queued | Made, about to be sent | Partner send: Queued | The job sends it |
| Sent | A send function took it | Partner send: Completed | The partner ships; the integration makes and submits the Delivery Note with the tracking number, so the stock leaves then and the work moves to Shipped |
| Send failed | A try failed (the partner was down) | Partner send: Failed, with its next try | Tried again by itself; after the last try, **Send again** |
| Refused | The partner said no (`PartnerRefused`: an item it does not know, an address it cannot ship to), with its reason on the order's timeline | Partner send: Failed, its Error the reason, no next try | A person fixes the cause, then **Send again**, or **Cancel at partner** to free the lines |
| Cancelling | A person asked the partner to cancel | Partner cancel: Queued | The job asks the partner |
| Cancelled | The partner confirmed the cancel (or it never took the request) | Partner cancel: Completed (or Partner send: Cancelled, with no call) | The order can be cancelled; a line moved to another Partner point goes there in a new request; **Send again** puts the lines it held that are still on its point in a new request, with the quantities the order has now |
| Cancel failed | A cancel try failed | Partner cancel: Failed, with its next try | Tried again by itself; after the last try, **Cancel at partner** again |
| Cancel refused | The partner will not cancel (it has shipped) | Partner cancel: Failed, its Error the reason | The order stays; the integration's Delivery Note comes as usual, and a return goes the ERPNext way |

- **When a line is sent.** Its work is **With partner** (the order is submitted and paid, not on hold), and the line's
  own stock is all reserved: a stock line, not drop shipped, with something left to ship. With "Allow part shipments",
  a line still short waits and goes in a later request of its own once its stock is reserved: the partner is never
  asked to ship stock we have not set aside, as the Ship queue's pick sheet takes only reserved stock. A Ship or Pickup
  point's lines are never sent, and one request holds only one point's lines.
- **How.** The stage refresh (`orders.refresh_works`) asks for a merged job for the order (`shared/merged_jobs.py`).
  The job gives the lines a reference, makes the send's Integration Request, saves that, then calls the send functions
  in install order; the first that returns True has sent it. The save never waits for the partner, and a function that
  fails never blocks or rolls back the order: its own writes are undone, and the Integration Request records the
  failure.
- **Sent once.** A line with a reference is never put in a new request, so a re-save or a later stage refresh (a
  payment, a hold and resume, stock reserved again) sends nothing twice. A save keeps the reference and status stored
  on its lines, even from a form opened before the send. A request keeps its reference across tries and on its
  cancel, so a try whose answer was lost and a retry are one order at the partner, when the integration gives it the
  Request ID. A line of a cancelled request waits for Send again; one moved to another point leaves the request and
  goes to its new point's partner.
- **Retry.** Each failed try goes to the **Error Log**, with the order as its reference. The request is tried again
  10, 20, 40, 80 and 160 minutes later (a scheduled job every 10 minutes): 6 tries in all, about 5 hours, as Saleor's
  webhooks and OCA's queue_job stop after 5 retries. Then it waits for a person. The same job picks up a call left
  Queued for 10 minutes, whose job was lost. **Send again** (on the order) or **Retry** (on the Integration Request)
  sends it now, under the same reference, with fresh tries. While the order is On Hold, Closed or not submitted, nothing is sent: a send waits, with
  no try counted, and goes when the order is back (a cancel still goes).
- **Cancel: the partner decides first** (the captain's call, as Shopify and Medusa). A Sales Order whose work the
  partner may hold (Sent, Send failed, Cancelling, Cancel failed, Cancel refused) cannot be cancelled: ERPNext says to use **Cancel
  at partner** first. That button asks the partner, with the same retry; when it confirms, the request is Cancelled and
  the order can be cancelled. A request the partner never took (Queued, Refused) is cancelled at once, with no call, and
  an order cancel does that by itself. While a request holds a line, the line cannot be removed, changed in quantity or
  unit, or moved to another point, on the form or with Update Items. Only the partner's answer, through a cancel
  function, cancels a request it holds: a company that plugs in a send function plugs in a cancel function too, as a
  Medusa provider implements `cancelFulfillment`. A partner that cannot answer by system gets a cancel function the
  company writes, for example one that emails the partner and returns True. After a refusal the order stays and the
  goods come back as a return. Closing an order does not tell the partner.
- **After 90 days.** Frappe's log clean-up (Log Settings) deletes Integration Requests after 90 days. Nothing needs an
  old one: the reference and status are on the lines, so an open order is still not sent twice, still waits for the
  partner before it cancels, and still ships. Send again or Cancel at partner on a request whose call was cleared makes
  a new Integration Request under the same reference.
- **Not in the hooks:** changes to a sent request (quantities, address). Cancel it at the partner, change the order,
  and use Send again: the lines go in a new request as the order has them now.

## Tabs come from the point

Saving a point makes its tabs (`shipping/layouts.py`): one shared list layout of Sales Order per stage it shows, named
as its Tabs table says, in its order (the layout's `layout_order`). It renames and orders the tabs it made, deletes the
tab of a stage it no longer shows, and deletes all of them when it is disabled or deleted. A tab is the point's while
its filters are exactly the ones the point makes; a tab staff changed in Desk is theirs, and stays as they left it. The
point makes no tab with the name of another shared layout, so it never makes a second tab beside one staff changed.

**In the layout menu** (Sales Order list > the view menu > List), each point's tabs show as one submenu named after the
point, with the stage as each row's name ("Ship queue" > "Awaiting payment"). Other shared layouts and a person's own
layouts stay as rows. A layout is a point's tab by its filters, the same test as above, so a tab staff changed in Desk
stays a plain row. Hub Core lists Sales Order in the `layout_menu_groups` hook, with `shipping/layouts.py`
`point_tab_groups` as its function (see [Layout menu groups](layout-menu-groups.md)).

## Renaming a point

Rename a point from its title in Desk. Frappe moves every Link to it (`rename_doc`: the Sales Order lines, the orders'
Set Fulfillment Point, the Shipping Rules). `after_rename` then moves the tabs
(`layouts.rename_tabs`): their filters name the new point, and a tab name that starts with "<old>: " starts with
"<new>: ", in the Tabs table and on the layout. A tab name staff chose stays. The default flag and the "made once" mark
need nothing: the first is on the record, and the second holds no name, so the renamed default point is not made again
under "Ship queue". A site that already has the point does the rename by hand, in Desk. A point cannot be merged into
another, because its lines would keep the stages of its type.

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
- **Integration Request** is Frappe's log of one call to another system, and each send and cancel is one: its service,
  Request ID (the reference the partner gets), Request Data (the lines), status, error and output, and the order as its
  reference document, with no DocType of Hub Core's. It gets the two custom fields it lacks, **Tries** and **Next Try
  At** (`integration_request/custom_fields.py`), the one database index it lacks, on Request ID, so locking a
  request's calls takes only those rows, and a **Retry** button for a failed call
  (`integration_request/retry.py`; a service names its retry in the `hub_erp_integration_retry` hook, so a later
  integration plugs in its own). Frappe clears it after 90 days and it has no line table, so what must last is on the
  **Sales Order Item**: the reference and where the request stands (two custom fields, as no ERPNext field says that a
  partner holds the line). The line's stage (With partner, Shipped) stays the ship queue's. **Error Log** holds each
  failed try, as for Hub Core's other background jobs, and the **scheduler** tries it again.
- **Drop ship** (`delivered_by_supplier`) stays as ERPNext has it: the supplier ships its own stock, so it is not a point.
- **Delivery Note**, **List Filter** and **Sales Order Item** carry the work, the queue and the stage: no Hub Core record
  per order and point is needed.

Not yet: paying at pickup (the payment hold refuses a Delivery Note until the order is paid).
