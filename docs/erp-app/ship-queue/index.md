# Ship queue

The ship queue is the ERP's Sales Order list, with a stage on each submitted order. People ship only orders whose
stock is **reserved** (the ERP's Stock Reservation, Stock Settings > Stock Reservation), because reserved stock is held
for that order: no other order can take it, and a Pick List that picks it makes the Delivery Note fail. So a pick
sheet printed from the Ready stage has its stock. `apply_shipping` runs on every install and migrate of an ERP site.

- [Stages](stages.md): The stage of each order, its sort, and the stage that waits for payment.
- [Tabs and pick sheets](pick-sheets.md): The tabs, Print pick sheets, notes made by hand, and Hand over at a Pickup point.
- [The part scan](part-scan.md): The part scan check on a pick sheet or a Pick List, and how each scan is saved.
- [Tracking and finish](tracking-and-finish.md): The tracking scan, the auto finish, and the Pick List finish.
- [Open a pick sheet by scanning](open-by-scan.md): Open a pick sheet by its number, and the barcode its print format must show.
- [The Short button](short.md): A part runs out halfway through a pick sheet.
- [Reserve stock](reserve.md): Reserve stock, the automatic reserve, and the two choices in Stock Settings.
