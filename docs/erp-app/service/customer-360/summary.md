# The summary on the Customer form

- **The Customer form shows the summary at the top**, above the tabs, so it is on every tab (`public/js/customer.js`, in `doctype_js`, placed by
  `hub_erp.service.place_section`, so Desk's CSS gives it the side and bottom space of the fields below). It has no title. It is drawn again on each refresh, so a saved change shows, and it is not drawn for a customer that is not saved yet. The form below it is
  the framework's.
- **Register a serial, with no case.** The summary's header has a **Register a serial** button next to **New case**. It opens the Register dialog
  (`public/js/register_serial.js`, see [the pickers of the case](../pickers/index.md#service-the-pickers-of-the-case)) for this customer; the customer can be changed in the dialog. The dialog takes over a serial that
  exists with no owner or a dealer owner, and makes a new one. After it saves, the summary is read again, so the new machine is in **Machines**.
- **The header.** Name, phone, email and address (the name is not a link: the form is open), and the buttons **Call** (`tel:`), **Email** (`mailto:`), **Open chat** (the Conversation of the
  customer's latest case that has one; http and https only), **Register a serial** (see above) and **New case** (a new Issue for the customer).
- **Right now**: the counts of the open cases, the visits booked, the draft RMAs and the open Sales Orders, and a list of those orders.
  **Machines** (the heading counts all the customer's units, by a count query): each unit with one coverage chip (Covered, Partly covered, Out of warranty, Not covered, with the dates in its tooltip), chips for the
  open case, claim and RMA that name it, **New case on this serial** (a new Issue with the customer and that unit), and one next step: **Make claim** for a unit with an open case and no claim, **Start RMA** for a unit with no
  open work. **History**: the events of all the customer's units (hub_erp's sources of the Service History, `service/history_sources.py`: stock,
  coverage, installation, cases, RMAs, claims and visits), their cases that name no unit, and their RMAs with no line for one of those units
  (an RMA with one is shown under that unit), by day, newest first. A source a company app adds under `hub_erp_service_history` shows in the Service History report only.
- **Steps open a draft; the summary saves nothing.** Make claim is `claims.make_warranty_claim` and Start RMA is `rma.actions.make_rma`, the calls of the
  Create menu on the Issue and the Serial No, and the draft opens in its form. A step is offered only when the caller may create that document and, for
  Start RMA, may read the Issues, Claims and RMAs that would say the unit is busy.
- **One source.** `customer_360.get(customer)` reads the customer's contact and units as the summary the serial picker reads does (`customer_summary.contact_of`,
  `units_of`, with their per-DocType rights and the `hidden` list), so the coverage of a unit has one source, and adds `machines`, `now`, `orders` and `chat_url`. A part the caller may not read is empty (a count is 0) and named in `hidden`, and the summary says so.
  The Customer's address, which the ERP keeps with `<br>` line breaks, reads as one line in both.
