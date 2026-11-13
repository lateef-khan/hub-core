# Service: the pickers of the case

The two hard choices of a call, made inside the forms: which unit the customer means, and which items to send. Both are Desk
dialogs on the Issue form and the Warranty Claim form; no ERPNext field or button is changed. The words are generic: a "serial" is
a Serial No, an "item" is an Item. A company that says "machine" or "part" renames the labels with a Translation (Customize Form,
Change Label), which is data and not code.

**Pick a serial** (`public/js/serial_picker.js`, a button of the Issue form that is not Closed, also while the Issue is new). The
dialog has two ways to a serial, and neither is limited to the customer on the case.

- **Find a serial** searches every serial by the start of its number, as you type (Frappe's link search of Serial No,
  `frappe.desk.search.search_link`, so a person sees what their rights allow), in one call for each pause in typing. Each hit shows its
  model and its customer, and a **Pick** button. The serial that is exactly what was typed comes first. A serial's customer is who bought it from the company, often a dealer, while the caller on a
  case is often a gym or an end customer, so the search never filters by the case's customer.
- Under it, the customer's registered serials, each with the model and its coverage pills, and a **Pick** button. The list is
  `hub_erp.service.customer_summary.get`, so there is no new call. The customer can be changed in the dialog.

The serial of the case says **This case**. A pick puts the serial on the form, and the form's own handler fills the Customer from the
serial when the case has none and shows the coverage. A pick from the customer's list also sets the dialog's customer on the case.
The button **Register a serial** shows only when the serial typed in the search is not known yet (the search finds no serial with that number;
case and spaces do not count), for a brand-new unit. It opens the Register dialog with that serial typed.

A row the search found has its own **Register** button, next to **Pick**, when a customer can take that serial over: the unit is out of stock
(it has no warehouse) and its owner is empty or a dealer, the same rule `register_serial` applies (`registration.py`, one helper for both).
A unit that came from the Sage feed has no owner, so it can be registered here. A unit another customer owns, or that is still in stock,
shows only **Pick**. The row's **Register** opens the Register dialog with that row's serial.

Staff never hand-type an existing serial: they search, find it in the list, and Register from there. The Pick window asks the server once
for each search, for all the rows found (`registration.can_take_over_many`), and it drops the answer of an older search when a newer one has
been typed. A person who may not make a Serial No gets no **Register** on any row, and no error.

The **Serial No** box of the Issue form is not filtered either: it lists every serial whose number starts with what is typed, the exact
one first, and each one shows its model and customer under the number. Every Serial No box on the site now matches the serial number
from its start, the exact match first, and no longer matches item or customer text. Every Serial No link box and "Pick a serial" use one search,
the Serial No search rule (`link_query` and `search/rules.py`, see [Search](../search.md)), which Hub Core's search router gives to Serial No. It matches the number only,
from its start (`name LIKE 'text%'`, which reads the primary key and answers in milliseconds on a table of 470,000 serials), and
keeps the caller's filters, page and rights (`get_list`). It searches a DocType with a rule only, and it skips User Permissions only for a link
field marked "Ignore User Permissions", the same check Frappe's link search makes. Frappe's own search matches the text anywhere in the number, the model, the
model name and the customer, which reads the whole table (about 4.8 seconds a call). The model and the customer are shown, not
searched: a customer's name or the middle of a number finds nothing here (the Customer list's search box finds a customer by serial).
The columns shown are the Serial No search fields, to which `service/desk/serial_search.py` adds `item_code`, `item_name` and `customer`
(a Property Setter, once on each migrate; a field a company took out in Customize Form stays out). A typed `%`, `_` or `\` is
matched as typed. The Warranty Claim form's Serial No box has no filter.

**Register a serial** opens the Register dialog. It is also on the Customer form, with no case (see [Customer 360](customer-360.md)).

**Register a serial** (`public/js/register_serial.js`, `service/registration.py`). The customer's unit is made in one step: the Serial No
and a Warranty Coverage from the day it was bought. Customer, Serial No, Item (a registrable Item, see below) and Bought on are asked,
and Use when the Item's terms name two uses or more (`registration.uses_of`). Between Item and Use, the unit area holds what is known of the
serial as soon as it is typed, before a Use is picked (`show_unit` with `registration.unit_notes`: label and value lines and
yellow warnings, see [Warranty components](warranty-coverage.md); it asks again when Bought on changes). Under the form, the coverage view says what the coverage will be (`registration.preview`: the Item's terms for that use
counted from that day, component by component, by the same rule as every screen, and the company's start-date hook when the serial
is typed); it waits for the Use when one is asked. A Serial No field a company added and marked
Mandatory, or "Allow in Quick Entry" in Customize Form, is in the dialog too (`registration.extra_fields`); `register_serial` takes
no value for any other field.

- When the typed serial exists, the dialog fills the Model by itself (`registration.item_of_serial`). A serial new to ERPNext needs
  the Model picked. When the serial changes to a new one, a Model the dialog filled is cleared; a Model the person picked is kept.

- The Item list is `registration.registrable_items`. It finds the text anywhere in an Item's code or name through the Item
  rule's index (ERPNext's Item Search Index, see [Search](../search.md#items)), from the third character; when the index cannot
  answer, it reads the Item table for the text. A disabled Item or a template, which the index leaves out, is found by the start of its code,
  and is then dropped, as it is not registrable. A new serial's Item is checked again on the server with the same rule
  (`rule.is_registrable`). An Item is registrable when it is enabled, is not a template (`has_variants`) and is not a warranty plan,
  and it either gives a warranty (a Warranty Terms row gives days or lifetime, or the Item's `warranty_period` gives days) or has Has Serial No on. A
  serial that exists keeps its own Item, whatever that Item is. There is no shop filter, flag or setting in the rule.
- Bought on cannot be a day to come; the server refuses it. A Bought on before the day the unit shipped (`Serial No.shipped_on`) only
  warns: the unit area says so, and the registration goes through, since a caller's dates are rough.
- For a serial that exists, the unit area also says who sold it ("Sold through": the unit's `dealer`, or the dealer that owns it) and
  "Shipped on" (`registration.unit_notes`), as soon as the serial is typed, before the Use is picked. They are read-only: a person who cannot take the serial over sees neither.
- **Use.** An Item whose terms name two uses or more needs one of them; the server refuses none, and a use the terms do not name. An
  Item with one use takes it without asking. The coverage keeps the use (`Warranty Coverage.use`).
- A serial that does not exist is made with the customer as owner (`Serial No.customer`), so it is theirs also when the model gives no
  coverage; the Warranty Coverage it gets has the serial itself as its source.
- A serial that exists with no owner (it left the factory, or went to a dealer) is taken over by the customer. So is a serial a
  dealer owns (a Customer of the dealer group, such as the buyer on a Delivery Note): the dealer moves to the unit's `dealer`
  ("Sold Through") when that is empty, and stays there. A serial of another customer that is not a dealer, of another model, still in the company's stock (it has a warehouse), or that is registered to this customer already, is
  refused.
- The Serial No and the coverage are one transaction. The person needs the right to create a Serial No and a Warranty Coverage, which
  a company gives its service staff (see [Rights by screen](rights-by-screen.md)).
- **Proof of purchase** is an optional Attach field. `register_serial` takes the file URL (`proof_of_purchase`) and points the File at the
  Warranty Coverage it made (`attached_to_doctype`, `attached_to_name`) with `document_type` "Proof of purchase" (see [Typed
  attachments](../typed-attachments.md#typed-attachments); when staff deleted or renamed that kind the File is attached with no kind); when the model gives no coverage the
  File goes on the Serial No. The file must be the person's own private upload that is not attached to a document yet (a receipt holds a name and an address), and the person needs the right to write it; any other file is
  refused and nothing is saved. Hub Core does not ask for it: whether a receipt is required is a company's rule.
- Not in the dialog: where the unit was bought. It is not a field of Hub Core; a company adds it as a Serial No field and it comes into
  the dialog by the rule above.

**Send items** (`issue.js`, `send_items.py`, `item_explorer.bundle.js`). A saved Issue that is not Closed has a **Send items** button. It
opens the **Item Explorer in a dialog**: the grid with its filter boxes, the Picked tray, and, when the model has an Exploded View, the
Drawing pane beside the grid. A **View** box (**List** or **List + Drawing**) shows only when the BOM has a drawing; the dialog opens with
the drawing unless the user last chose the list, and remembers the choice (the page's user settings, `item-explorer`, `picker_view`).
More than one drawing adds a **Drawing** box. The dialog opens on the default BOM of the case's serial's model
(`send_items.picker_filters`; with no BOM the grid lists every Item), and the BOM box changes it.

- Under each picked item the tray says **covered · $0.00** or **charged · $12.00**, and under the grid the dialog says "Warranty cost
  ... · Customer pays ...". The server prices the lines as the Sales Order will (`send_items.quote`: ERPNext prices the lines, a covered line
  is free, the warranty's cost is the stock cost). An item is covered when the unit's coverage covers it, by the item's own Warranty
  Component, else Support Settings' Component for Unlisted Parts (`warranty_gate.covered_items`), on the Issue Date of the Issue's open claim, or today when it has none.
  A quote needs the right to read a Warranty Claim.
- **Create claim and order** (`send_items.send(issue, items)`) makes the Issue's Warranty Claim with the picked items (the Issue's open
  claim takes them when there is one) and a draft Sales Order for the claim's items that no live order holds
  (`billing.make_sales_order`), in one transaction. Nothing is submitted: the form opens on the order, and a person submits it. Shipping
  stays the warehouse's Delivery Note (see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)). A Closed Issue, an Issue with no customer and an item with a
  quantity of 0 or less are refused.
- A quote saves nothing.

**Pick items** on a Warranty Claim: the Items table has the same dialog with the button **Add to Items**. The picks go into the table
through `hub_erp.item_explorer.add_to_table` (`uom_field: null`: the table has no UOM), each row starting Covered as the unit's coverage on
the claim's Issue Date covers its Item, and the tray prices them the same way. A Closed or Cancelled claim takes none.

Map, Registered-serial list on the Customer form's summary and the Serial No list, and the Case path bar and the other next-step buttons are not part of
this.
