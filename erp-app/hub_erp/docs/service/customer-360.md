# Service: the Customer summary and search

The Customer 360 summary lives in ERPNext's own Customer screens. There is no page of its own.

- **The Customer list has one more search box**, the first of the standard filter row, before ID (`public/js/customer_list.js`, in
  `doctype_list_js`). It takes a name, phone number (typed any way), email, serial no, or the number of a Sales Order, Delivery
  Note, Sales Invoice, Issue, Warranty Claim or RMA, and the list shows only the customers that point at it. Clearing the box, or **Clear all
  filters**, shows the normal list again. ERPNext's own boxes and filters work as before, and the search is added to them. The box is not a
  field of Customer, so it is kept out of Frappe's own standard filters (its filter area would turn it into a filter on a field of that name), and
  the list adds the customers it found to its filters when it asks the server.
- **In a Chatwoot tab, the box is filled for you.** An admin can add the Customer list as a Chatwoot Dashboard App. Chatwoot then shows it as a tab
  next to **Messages** in a conversation and sends it the conversation's contact. The list puts the contact's phone number in the box, so the list shows
  the customers of that number. No new page and no new field: it is the same list and the same box. How it works:
  - The list listens only when it is framed and `frappe.boot.hub_desk_origin` is set. That key is the origin of the site config `desk_url`
    (`service/chatwoot_tab.py`, an `extend_bootinfo` hook); a site with no `desk_url` has no key, and the list never listens.
  - It takes a message only from its own parent window and only from that origin. It reads the number from
    `conversation.meta.sender.phone_number`, then from `contact.phone_number`.
  - The number goes into the box as Chatwoot sends it (`+15125550142`), and the server reads it in the one form every number is stored in
    ([Phone numbers](../phone.md)), so it finds the same customer as `(512) 555-0142` and `5125550142`. No number leaves the list as it is.
  - Chatwoot sends the contact when the frame loads, which is before the list script runs. So the list asks again
    (`chatwoot-dashboard-app:fetch-info`) once it is ready.
  - One match stays on the list as one row; click it to open the Customer. No match shows Frappe's empty list and its own **New Customer** button.
    The agent can clear the box and search by name as usual.
  - **One step by hand, once, on prod:** in Chatwoot, **Settings > Integrations > Dashboard Apps**, add an app with a name (for example
    `Customer`) and the site's `/desk/selling/customer` address as its endpoint. Staging is not for this: its Cloudflare Access page refuses frames.
- **The Customer form shows the summary at the top**, above the tabs, so it is on every tab (`public/js/customer.js`, in `doctype_js`, placed by
  `hub_erp.service.place_section`, so Desk's own CSS gives it the side and bottom space of the fields below). It has no title. It is drawn again on each refresh, so a saved change shows, and it is not drawn for a customer that is not saved yet. The form below it is
  Frappe's own.
- **Register a serial, with no case.** The summary's header has a **Register a serial** button next to **New case**. It opens the Register dialog
  (`public/js/register_serial.js`, see [the pickers of the case](pickers.md#service-the-pickers-of-the-case)) for this customer; the customer can be changed in the dialog. The dialog takes over a serial that
  exists with no owner or a dealer owner, and makes a new one. After it saves, the summary is read again, so the new machine is in **Machines**.
- **The search.** `hub_erp.service.customer_360.find(query)` answers the list's box after a pause in typing, from two letters on. Every part of it
  reads an index, so it stays fast on a shop with hundreds of thousands of units and tens of thousands of customers. Each DocType is read with the
  caller's rights and one the caller may not read is skipped; a caller who may not read Customer sees the customer's id for its name. It gives at most 200 rows,
  so a long list of matches is not cut short.
  - **A customer by its words.** The name, alias, tax id, mobile no and email of a customer are in Frappe's Global Search index (a FULLTEXT index),
    and `find` asks it for every typed word of four letters or more at once, each as a required word start (`jane.doe@gmail.com` asks `+jane* +gmail*`), so a
    common word such as `gmail` does not fill the 200 rows before the customer typed is reached. Only the hits the caller may read are kept. Each word typed must
    be the **start of a word** in one of the customer's values: `jane`, `alv` and `jane alvarez` find Jane Alvarez, and so does `jane@example.com`. The **middle**
    of a word (`varez`) does not. Global Search writes each value as `Label : value` (`Mobile No : +1 512 ...`); the label is not a value, so `austin mobile`
    finds Austin Mobile Gym Service and not every Austin customer that has a mobile number.
    Global Search does not index words of fewer than four letters on MariaDB, so a shorter word (`gym` in `peak gym`) is checked on the values of the hits, and a
    name that is only short words, such as `Bo Li`, is found by the start of its id, which is the name. The customer's id (its name) is also matched from its start,
    by the primary key. MariaDB's MyISAM tables also leave a list of common words (such as `best`) out of the index, so `find` always also asks for the longest
    word alone, adds those hits, and checks every word on the values: `best fitness` finds `Best Fitness Equipment` even when `Bestway Fitness` passes the
    query that asks for every word. `Bestway Fitness` is found too, as `best` starts its word `Bestway`.
  - **A serial no or the number of a document** (Sales Order, Delivery Note, Sales Invoice, Issue, Warranty Claim, RMA) is matched from its **start**
    (`name like 'text%'`), in the order of its name, so the primary key is read and no table is scanned. **The middle of a serial no or of an order number no
    longer finds it**: `F85` finds `F85-JA-0001`, and `85-JA` does not. Type it from its first character. An index on Serial No `customer` (below) lets the
    search read only the units that have an owner.
  - **A phone number** (`customers_by_phone`): every number is stored in one form, `+1-5125550142`, in the phone rows of a Contact ([Phone numbers](../phone.md)),
    so the search reads one column, `Contact Phone.phone`.
    - **A whole number**, typed any way (`(512) 555-0142`, `5125550142`, `+15125550142`; with no country code it is read in the country of System Settings), is an exact match
      on that column, which has an index (`service/phone_index.py`). The Contacts found give every Customer that links to them (Dynamic Link, `link_doctype` Customer), read
      with the caller's rights, so a number on a contact that is not the primary one, in a contact's second row, or on a contact of two customers, finds those customers. A
      number that has an extension (`+1-5125550142,204`) is found by the number without it. The match reads the table, not Global Search, so a contact saved a moment ago is found at once.
    - **The start of a number**, four digits or more (`512555`, `(512) 555`), is read through Global Search, in the Customers (their `mobile_no`) and the Contacts (every row of their
      phone table, `service/desk/search.py`). **The middle and the end of a number are not found**: `0142` finds nothing, as an index cannot read the end of a value. Type the number from
      its start.
  - **The index is up to 15 minutes late.** Frappe writes a saved record into Global Search from a queue that a scheduler job empties every 15 minutes. So
    for up to 15 minutes after a save, a new or changed Customer or Contact is not found by the words of its name or its email, nor by the start of a number. A whole number
    is not read from the index, so it is found at once. Names and emails have no such fallback.
- **The header.** Name, phone, email and address (the name is not a link: the form is open), and the buttons **Call** (`tel:`), **Email** (`mailto:`), **Open chat** (the Conversation of the
  customer's latest case that has one; http and https only), **Register a serial** (see above) and **New case** (a new Issue for the customer).
- **Right now**: the counts of the open cases, the visits booked, the draft RMAs and the open Sales Orders, and a list of those orders.
  **Machines** (the heading counts all the customer's units, by a count query): each unit with one coverage chip (Covered, Partly covered, Out of warranty, Not covered, with the dates in its tooltip), chips for the
  open case, claim and RMA that name it, **New case on this serial** (a new Issue with the customer and that unit), and one next step: **Make claim** for a unit with an open case and no claim, **Start RMA** for a unit with no
  open work. **History**: the events of all the customer's units (hub_erp's sources of the Service History, `service/history_sources.py`: stock,
  coverage, installation, cases, RMAs, claims and visits), their cases that name no unit, and their RMAs with no line for one of those units
  (an RMA with one is shown under that unit), by day, newest first. A source a company app adds under `hub_erp_service_history` shows in the Service History report only.
- **Long lists load as you scroll.** Machines and History are cards of a fixed height that draw only the rows on screen, in the shared virtual list
  (`public/js/virtual_list/`, see [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)), and ask the server for the next page before the end:
  `customer_360.machines_page(customer, start)` (units by Item Code, then Serial No; the open case, claim and return are read for the units of the page only)
  and `history_page(customer, start)`. A page is `{rows, next_start}` of 20 rows (a page of Machines has the `total` too) (a caller can ask for fewer, at most 100). `get`, which the summary reads first, has the counts of Right now (count queries), the open orders,
  the header and the first page of Machines; the History card asks for its first page when it is drawn, so the summary does not wait for it. A customer with thousands of units is no longer cut to 500.
  `history_page` reads the History at the database (`service/customer_history.py`): each source is one query, newest first, that starts right after the last
  row of the page before (its day, source, date, document and unit, which `next_start` holds) and stops a row past the page; the page merges them. So a page
  reads one page from each source, never the whole history, and nothing is cut: every unit and every case of the customer comes in turn.
  A source finds the customer's units by a subquery on Serial No `customer`, not by a list of them, and reads the lines of a return or a Maintenance Visit
  for the rows of its page only, so a page costs the same for a customer with 5 units or 5,000. RMA Item `serial_no` and `replacement_serial_no` are indexed for it, and each is read by its own half of a `union`, so each uses its index.
- **Steps open a draft; the summary saves nothing.** Make claim is `claims.make_warranty_claim` and Start RMA is `rma.actions.make_rma`, the calls of the
  Create menu on the Issue and the Serial No, and the draft opens in its form. A step is offered only when the caller may create that document and, for
  Start RMA, may read the Issues, Claims and RMAs that would say the unit is busy.
- **One source.** `customer_360.get(customer)` reads the customer's contact and units as the summary the serial picker reads does (`customer_summary.contact_of`,
  `units_of`, with their per-DocType rights and the `hidden` list), so the coverage of a unit has one source, and adds `machines`, `now`, `orders` and `chat_url`. A part the caller may not read is empty (a count is 0) and named in `hidden`, and the summary says so.
  The Customer's address, which ERPNext keeps with `<br>` line breaks, reads as one line in both.
- **The index.** ERPNext has no index on Serial No `customer`, so each question "which units does this customer own" read the whole table (467,519 rows on a big shop: about 2.5 seconds for the
  summary and for the search). `service/serial_no_index.py` makes the index as a Property Setter (`search_index`, as Customize Form makes it) on every install and migrate, and brings the column up to it.
  A site whose Customize Form already has a Property Setter for it, on or off, keeps it.
- **Look and build.** A frappe-ui app, on the shared setup of `frontend/` (see [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)): `frontend/src/pages/customer_360/`, built into
  `public/frontend/customer_360/` by `bench build`, and drawn into the form with `mountPart`. frappe-ui draws it: `Avatar`, `Button`, `Badge`,
  `Alert` and `Skeleton`, in frappe-ui's colours, which are the Espresso tokens Desk shares. No shop theme, no custom colours. Its logic (chips, links,
  timeline, steps, the paged list) is plain modules in `lib/` with tests; the components have tests too (`App.test.js`). `@framework/ui` is not used: none of
  its components fits (its `ActivityTimeline` is the comments and versions of one document, and the History is a merge of events of many).
  The form script gives the app `call` (`get`, `machines_page`, `history_page`), `xcall` (a step asks any whitelisted method for its draft), `openDraft`, `newCase`, `formLink`, `formatDate` and `today`.
- **Old sites.** Hub Core keeps no migration code for the removed page. A site that had the page keeps its Page record, its row in the Selling
  sidebar and the "Customer 360" shortcut of the Service Desk Workspace until they are deleted once by hand.

**Checking it.** `service/__tests__/test_customer_360.py` and `test_customer_history.py` (Frappe mocked), `frontend/src/pages/customer_360/` (`npm test` in `frontend/`: the logic and the
components) and `public/js/__tests__/customer.test.js` and `customer_list.test.js` (`npm test` here: the Desk scripts). On a test site: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_customer_360`.
