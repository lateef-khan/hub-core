# Pick a serial

**Pick a serial** (`public/js/serial_picker.js`, a button of the Issue form that is not Closed, also while the Issue is new). The
dialog has two ways to a serial, and neither is limited to the customer on the case.

- **Find a serial** searches every serial by the start of its number, as you type (the framework's link search of Serial No,
  `frappe.desk.search.search_link`, so a person sees what their rights allow), in one call for each pause in typing. Each hit shows its
  model and its customer, and a **Pick** button. The serial that is exactly what was typed comes first. A serial's customer is who bought it from the company, often a dealer, while the caller on a
  case is often a business or an end customer, so the search never filters by the case's customer.
- Under it, the customer's registered serials, each with the model and its coverage pills, and a **Pick** button. The list is
  `hub_erp.service.customer_summary.get`, so there is no new call. The customer can be changed in the dialog.

The serial of the case says **This case**. A pick puts the serial on the form, and the form's handler fills the Customer from the
serial when the case has none and shows the coverage. A pick from the customer's list also sets the dialog's customer on the case.
The button **Register a serial** shows only when the serial typed in the search is not known yet (the search finds no serial with that number;
case and spaces do not count), for a brand-new unit. It opens the Register dialog with that serial typed.

A row the search found has its own **Register** button, next to **Pick**, when a customer can take that serial over: the unit is out of stock
(it has no warehouse) and its owner is empty or a dealer, the same rule `register_serial` applies (`registration.py`, one helper for both).
A unit that came from another system has no owner, so it can be registered here. A unit another customer owns, or that is still in stock,
shows only **Pick**. The row's **Register** opens the Register dialog with that row's serial.

Staff never hand-type an existing serial: they search, find it in the list, and Register from there. The Pick window asks the server once
for each search, for all the rows found (`registration.can_take_over_many`), and it drops the answer of an older search when a newer one has
been typed. A person who may not make a Serial No gets no **Register** on any row, and no error.

The **Serial No** box of the Issue form is not filtered either: it lists every serial whose number starts with what is typed, the exact
one first, and each one shows its model and customer under the number. Every Serial No box on the site now matches the serial number
from its start, the exact match first, and no longer matches item or customer text. Every Serial No link box and "Pick a serial" use one search,
the Serial No search rule (`link_query` and `search/rules.py`, see [Search](../../search/rules.md)), which Hub Core's search router gives to Serial No. It matches the number only,
from its start (`name LIKE 'text%'`, which reads the primary key and answers in milliseconds on a table of hundreds of thousands of serials), and
keeps the caller's filters, page and rights (`get_list`). It searches a DocType with a rule only, and it skips User Permissions only for a link
field marked "Ignore User Permissions", the same check the framework's link search makes. The framework's search matches the text anywhere in the number, the model, the
model name and the customer, which reads the whole table (several seconds a call on a big table). The model and the customer are shown, not
searched: a customer's name or the middle of a number finds nothing here (the Customer list's search box finds a customer by serial).
The columns shown are the Serial No search fields, to which `service/desk/serial_search.py` adds `item_code`, `item_name` and `customer`
(a Property Setter, made once; a field a company took out in Customize Form stays out). A typed `%`, `_` or `\` is
matched as typed. The Warranty Claim form's Serial No box has no filter.
