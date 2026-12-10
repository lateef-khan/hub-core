# Ship queue: reserve stock

**Reserve stock** (after a restock). The ERP reserves by itself only when a Sales Order is submitted with stock on
hand, or when a Purchase Receipt comes from a Purchase Order made for that order. Stock from any other document
reserves nothing by itself, so Hub Core does it (see **Automatic reserve** below). When Stock Settings > "Auto Reserve
Stock" is off, or after a priority change, use the button: in "Ship queue: Back ordered", tick the orders, then
Actions > Reserve stock. It runs the ERP's
Sales Order reserve on each order still in Back ordered, one at a time in queue order, so the first orders get the
stock first. The orders now fully reserved move to Ready. With "Allow part shipments", a partly reserved
order is already in Ready: tick it there too, and Reserve stock tops up its missing lines in the same queue order.
It needs the rights of the ERP's Stock Reservation > Reserve (write on each Sales Order, create on Stock Reservation
Entry); an order you may not change is skipped with "no permission for this order". An order with a line the ERP
will not reserve (its Reserve Stock box off, or a group warehouse) stays Back ordered, and with "Fill whole orders
first" Reserve stock skips it with "a line cannot be reserved". Both actions lock each order while they work on it,
so two people running them at once cannot pick or reserve one order twice.

**Automatic reserve** (`shipping/auto_reserve.py`). While the ERP's Stock Settings > **Auto Reserve Stock** is on
(there is no setting of Hub Core's own), stock that comes in runs Reserve stock by itself, in the background after
the document is submitted. It starts from any document that adds stock to a warehouse: a Purchase Receipt, a Stock
Entry receipt or transfer, a Stock Reconciliation that raises a balance (or the cancel of one that lowered it), a
customer return, or a cancelled Delivery Note. Each line that adds stock asks for the **merged job** (see
[Merged jobs](../merged-jobs.md)) for its item and warehouse, with the document as a note, so an import of many documents
shares one running job and one waiting job and never fills the framework's queue (long queue). The job runs as Administrator.
For each item and warehouse it looks only at the orders in Back ordered (and with "Allow part shipments" the partly
reserved ones in Ready) that have a line waiting for that part in that warehouse. It takes them in queue order, the same
code as the button, so both ship queue choices below apply. Each order it reserves gets a comment that names every
document of the run that brought the part in, and each order is committed on its own. An order that fails goes to the
Error Log (with the order as its reference) and the others go on. There is no nightly job and no catch-up: if the job
queue Redis loses its list, staff press **Reserve stock**.

ERP built-ins checked first: Auto Reserve Stock (only at Sales Order submit), Auto Reserve Stock for Sales Order on
Purchase (only a Purchase Receipt from a Purchase Order made for that order) and Stock Reservation from a Pick List.
None reserves for another document, a transfer or a return, or for an order already waiting, so the job
adds that and nothing else.

**Two choices in Stock Settings**, right after "Auto Reserve Stock" (`shipping/settings.py`):

- **Ship Queue: Partly Reserved Orders**: "Ship whole orders only" (the default) or "Allow part shipments". With part
  shipments, a partly reserved order is Ready too, and its pick sheet carries only what is reserved. Changing it
  works out the stage of every open order again, in the background.
- **Ship Queue: Reserve Stock After a Restock**: "Fill whole orders first" (the default) skips an order whose missing
  lines the free stock cannot fully cover, so stock is not spread over orders that still cannot ship. "Spread in
  queue order" lets each order in turn take what it can, and an order that got nothing is skipped with "no free
  stock" or "a line cannot be reserved" (the ERP's "Allow Partial Reservation" applies).

The ERP reserves stock only in the warehouse of the order's line, never in a group warehouse. Keep each part's stock
in the warehouse its Sales Order lines use (the Item's default warehouse), or nothing gets reserved and every order
stays Back ordered.
