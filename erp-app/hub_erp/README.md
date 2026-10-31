# hub_erp

A Frappe v16 app for a company whose ERPNext is the front door (ADR 0009). Staff sign in to the ERP,
and the Hub signs them in through the ERP's own OAuth server. This app is the ERP's side of that:

- every ERP user gets a Person id, a UUID, which is the `sub` of the ID token the Hub reads;
- the ERP becomes the OpenID Connect issuer, with the Hub's OAuth Client;
- people sign in with an email link, at a short `/signin` address;
- the Hub gets an API user with one narrow role that reads and changes Users.

It also sets up the rest of the company's ERPNext site from code, so a new site needs no browser and a
second run changes nothing: the setup wizard, the brand, Frappe's own links hidden, each user's modules
by role, first-name usernames, the S3 bucket, the app drawer and the external apps. The company app adds
its own setup steps to the same run.

It is the ERP's half of staff sign-in: the ERP is the OpenID Connect issuer, and this app gives every
ERP user a UUID Person id. The two halves change together, so they ship with the same Hub Core version.

Company values (the Hub's client id and name, the roles, the email account name, the Company, the
module map) come from the company's own Frappe app, through hook keys. Settings that are secret or
differ by environment (SMTP, S3, the brand) come from environment keys. The company keeps no copy of this app: its ERPNext image
copies it from a files-only image at build time.

## What it adds

| Folder | Does |
| --- | --- |
| `front_door/person_id.py` | Gives every user a UUID Person id in their `frappe` Social Logins row (`doc_events`, User `before_validate`) |
| `front_door/setup.py` | `apply`: the roles, a UUID for each user that lacks one, the issuer, `host_name`, the OAuth Client and the site config keys `hub_url` and `desk_url`; with `open_webui_url` or `desk_program_url`, the OAuth Client of Open WebUI or of the desk program |
| `front_door/email.py` | `apply_email`: the one outgoing Email Account and email-link sign-in |
| `front_door/sign_in_link.py` | The email-link email carries `<site>/signin?key=...`. `templates/emails/login_with_email_link.html` and a `website_redirects` rule in `hooks.py` send `/signin` to Frappe's `login_via_key`. `login_via_key` (an `override_whitelisted_methods` hook) lets Frappe sign the person in, then sends a desk user whose role has a home page to it, as the password sign-in does |
| `front_door/passwords.py` | `lock_passwords` / `unlock_passwords`: password sign-in off / on |
| `hub_api/` | The Hub's API user `hub-api@erp.invalid` and its role `Hub User Manager` |
| `site_defaults/site_defaults.py` | `apply_site_defaults`, on every install and migrate: System Settings `disable_system_update_notification` on; with Frappe CRM installed, CRM's standard "About" menu item hidden |
| `shop/` | The shop, on Frappe's Webshop (`required_apps` brings `webshop` and its `payments`): on every install and migrate, the site defaults of a shop, the Website Theme "Hub Shop", and the order of the installed apps; the Pay button and `set_as_paid` fixes for Frappe 16; search that puts the exact part code first; the script that opens the product list as a grid; the catalog rule, which says which Items the shop lists (Shop Catalog Settings, see "The catalog rule"); the finished good filter, a box with a tree of finished goods (levels the company sets) that narrows the product list to the parts that fit the finished goods a visitor ticks (see "Shop" and "Finished good filter") |
| `barcodes/` | Barcodes made from the id, so a scan field finds a part or a bin: Stock Settings `barcode_from_item_code` (off) makes Item `before_validate` give a stock Item with no barcode an Item Barcode equal to its item code; the Print Formats "Part Label" (Item) and "Bin Label" (Warehouse), made once (see "Barcodes") |
| `shipping/` | The ship queue on ERPNext's own Sales Order list: a stage for each submitted order worked out from its reserved stock, its Delivery Notes and its status (On hold, Back ordered, Ready, Picking, Shipped), a Ship Priority check, a list layout per stage, "Print pick sheets" (draft Delivery Notes of the reserved stock, one PDF in the "Pick Sheet" format) and "Reserve stock", and two choices in Stock Settings (see "Ship queue") |
| `item_suppliers/` | Many suppliers per Item, found by any of their part numbers: `apply_item_suppliers` (every install and migrate) makes the Item Supplier fields `supplier_part_name` and `min_order_qty` and the Item field `supplier_part_numbers`, and adds that field to the Item's search fields; `part_numbers.py` fills it on Item `validate` (see "Supplier part numbers") |
| `spec_attributes/` | Descriptive attributes of a part that make no variants (Odoo's no-variant attributes): `apply_spec_attributes` (every install and migrate) makes the Item table `spec_attributes` and the Item Group table `spec_attributes`; Item `validate` fills the expected rows and checks the values; the Query Report "Same Spec Items" (see "Spec attributes") |
| `typed_attachments/` | A kind and a language for any attached file: the Custom Fields `document_type` and `file_language` on Frappe's File, the DocType `File Document Type` (the list of kinds, in `hub_erp/`), and `public/js/typed_attachments.js`, which asks for both before a form's sidebar attaches a file (see "Typed attachments") |
| `item_explorer/` | The Desk page "Item Explorer" (a Vue grid in `public/js/item_explorer/`) and the whitelisted calls `get_page`, `get_columns`, `get_children`, `get_files`, `search_boms` and `previous_bom`: every Item, or the parts of a BOM or an Item Group, paged on the server, with a tree, stock, Reserved, Backorder, Available and On Order, a hint at an alternative in stock for a short part, a compare of two BOMs, a site limit on the rows of a call and money columns a company adds (Item Explorer Settings), and a filter box under the heading of Item, Item Name and the text fields of BOM Item (see "Item Explorer") |
| `purchasing/` | On a site with ERPNext, on every install and migrate: the order cycle fields on Supplier Group, with the rule for its next order date, and the "Purchasing" section of Buying Settings, with its defaults; the "Draft Purchase Orders Ready" Notification, made once (see "Purchasing settings"); a Contact mark for who gets the PO email, a Purchase Order's "Send to supplier" button that mails an Excel with no prices, and the "Sent" state of a draft PO (see "Purchasing"); an "Apply" button on a supplier's PI (a Supplier Quotation) that writes its accepted prices, quantities and links to the draft PO and confirms it (see "Apply a supplier's PI") |
| `ordering/` | A daily job, and the "Make drafts now" button on Supplier Group, that make each group's draft Purchase Orders for the parts that are due, through ERPNext's own Material Request code (see "Ordering") |
| `retiring/` | A retiring part is an Item with Allow Purchase off: the ordering and usage jobs leave it alone, turning Allow Purchase off warns about open Purchase Orders (Item `validate`), and a Sales Order cannot take more of it than the free stock (Sales Order `validate`, and `before_update_after_submit` for Update Items) (see "Retiring a part") |
| `supplier_pi/` | A supplier's PI on ERPNext's Supplier Quotation: the Item filled from the supplier part number, a Purchase Order link, the check of each line against the price list and the PO, and a "Check again" button (see "Supplier PI") |
| `usage/` | A daily job, and the "Recompute usage" button on Buying Settings, that write each stock item's daily usage from the Stock Ledger, and, in the reorder mode "From usage", its Auto re-order row (see "Usage") |
| `exploded_view/` | A drawing of a machine with hotspots at its callouts: the DocTypes `Exploded View` and `Exploded View Hotspot`, the setting "BOM Item field that holds the callout number" (Exploded View Settings), the whitelisted call `get_view` that joins the hotspots to the machine's BOM lines by that field, the "Import from PDF" action that makes the web drawing and the callouts from the PDF, the calls for the viewer's panel (`get_part_info`, `drawings_for_part`, `drawings_for_bom`), and the Item form's list of its drawings (see "Exploded View"); its Desk viewer is the page `exploded-view-viewer` and the bundle `public/js/exploded_view/` |
| `service/` | Warranty coverage as its own record: the DocType `Warranty Coverage` (module `Hub ERP`), made by a Delivery Note or a Sales Invoice, voided by a sales return or a cancel, with the Serial No's warranty dates, maintenance status and customer kept as a copy of it. `coverage.resolve`, `register`, `void`, `move` and `transfer` are the API for a company app; `transfer.py` and `public/js/serial_warranty.js`: the buttons of the Serial No form that move a unit to a second owner or void its warranty (see "A second owner"). `claims.py`: an Issue that names the unit, a "Warranty Claim" button on it, the claim's `parts` table (`Warranty Claim Part`), and the coverage the forms and the claim show (see "Service: intake and order"). `customer_summary.py`: the one whitelisted call `get(customer)` behind the serial picker of the Issue form and the Customer 360 page (see "Service: the case screen"). It bills a claim too (`billing.py`: a Quotation, a Sales Order and a Sales Invoice made from its parts and its visits' time, the free lines of covered parts, and a Stock Entry for the parts that came out; see "Service: parts and billing"). It also keeps the installed base: where and when a unit was installed (from the Installation Note), the Script Reports "Installed Base" and "Service History", and the hook `hub_erp_service_history` (see "Service: installed base") |
| `service/desk/` | The front door of the service side: the Workspace "Service Desk" (five Number Cards, two quick lists, nine shortcuts) that is the home of the role Support Team, the Role Profiles "Service Agent" and "Service Manager", the rights Support Team lacks, a new Issue in its full form, a "Service" group in the Connections of Customer and Serial No, and what Ctrl+K finds: a unit by its owner, a return by its customer, a claim by its unit, a customer by a phone number typed without spaces (see "Service: the front door") |
| `service/phone_visit.py`, `frontend/`, `hub_erp/page/my_visits/` | The technician's phone page: the Desk page `my-visits`, a Vue app built with frappe-ui (`frontend/`), and the calls behind it (see "Service: the phone page") |
| `service/dealers/` | Dealers, the ERPNext way: a dealer is a **Customer** in the dealer group of Support Settings (ERPNext's Sales Partner is a commission record, not a buyer). A unit keeps the dealer it was sold through (`Serial No.dealer`, `shipped_on`), a delivery to a dealer starts no warranty, and the end customer's registration takes the unit over (see "Service: dealers") |
| `service/contractors/`, `hub_erp/page/contractor_explorer/` | Outside repair companies: a contractor is a Supplier in the contractor group, with the area it serves, its skills (the DocType `Service Skill`; a model it is certified for is one kind) and its labor pricing; a visit needs skills, must-have or nice-to-have; a Customer (a dealer, for one) has preferred contractors; a Contractor Assignment Rule ranks the contractors by fixed steps with settings and can offer a visit by itself, one contractor at a time, as a Contractor Offer that staff answer with its buttons or the contractor with signed Accept and Decline links (the Notification "New contractor offer", off until a company turns it on, emails them), and an hourly job that expires an offer past its reply time (the DocTypes `Contractor Assignment Rule`, `Contractor Offer`, `Preferred Contractor`); the Desk page "Contractor Explorer" lists the contractors ranked for a visit, and "Book visit" on a visit opens it in a dialog to pick one (see "Service: contractors") |
| `service/registration.py`, `service/send_items.py`, `public/js/register_serial.js`, `serial_picker.js` | The pickers inside the case's forms: "Pick a serial" and "Register a serial" on the Issue, and "Send items" on the Issue and "Pick items" on the Warranty Claim, which open the Item Explorer in a dialog (see "Service: the pickers of the case") |
| `public/js/explorer_grid/` | The parts every explorer grid shares (the Item Explorer, the Contractor Explorer): paging, the filter boxes under the headings, the sort, the picks and the Picked tray, and the grid's look (`grid.css`) |
| `service/rma/` | The return authorization: the DocTypes `RMA`, `RMA Item` and `RMA Type` (module `Hub ERP`), the buttons that make ERPNext's own documents for each outcome (Refund, Replace, Repair, Return), and the hooks that tell a line when those documents are submitted or cancelled. "RMA" under Create on an Issue, a Delivery Note, a Sales Invoice and a Serial No opens one (see "Service: RMA") |
| `service/agent_access/` | The AI agent's access: its own user `hub-agent@erp.invalid` and role `Hub Agent`, which may Read, Create and Write drafts and never Submit, Cancel or Delete; a review Workflow on Warranty Claim and on Task; Track Changes where ERPNext has it off; and a guard that keeps the agent out of a record a person has taken over (see "Agent access") |
| `navigation/` | Where the screens are: `apply_navigation` (every install and migrate) writes each Hub ERP screen as a row in the site's layer of the ERPNext sidebar that holds that kind of work, Stock, Quality or Setup (see "Where the screens are") |
| `site_setup/` | `run`: the setup engine. The setup wizard from `hub_erp_company`, then each step below, then the company app's `hub_erp_setup_steps` (see "Site setup") |
| `onboarding/` | Frappe's onboarding off (System Settings, Enable Onboarding) |
| `help_menu/` | The Help menu rows that open Frappe's About dialog or a Frappe or ERPNext page hidden (Navbar Settings) |
| `public/js/hide_frappe_links.js` | Frappe's own links taken out of the Desk in the browser (hook `app_include_js`; see "Frappe's own links") |
| `branding/` | The company's name and logo in System, Website and Navbar Settings, and FCRM Settings when CRM is installed; the standard email footer off; the website footer "© <name>" |
| `module_access/` | With `hub_erp_module_access`: each user's blocked modules from their roles (User `validate`, setup and every `bench migrate`) |
| `usernames/` | With `hub_erp_first_name_usernames`: a new user's username is their first name (User `before_validate`) |
| `s3/` | With the S3 app `erpnext_s3_integration` installed: the bucket, and four fixes to that app (see "S3") |
| `app_drawer/` | ERPNext named "ERP" and CRM "CRM" in the apps screen and the app switcher, with the Hub's icons (`public/images/app_drawer/`); a "Web Shop" tile that opens `/all-products`; the external apps' tiles in `get_apps` |
| `external_apps/` | With `hub_erp_external_apps`: the apps the drawer opens in a frame inside ERPNext, such as Desk, each for its roles. The DocTypes External App and External Apps Settings and the page `external-app` are in `hub_erp/` (see "External apps") |
| `public/js/sign_out_fan_out.js` | Signing out of ERPNext signs the user out of the Hub and Desk too (hook `app_include_js`; see "External apps") |
| `shared/` | `ensure_document`, `entry_point` (for `bench execute`), the environment reader and the hook reader |

Everything it changes in ERPNext is made by its code, never by hand, and a second run changes nothing.

## Supplier part numbers

An Item can have many suppliers: each is a row of the Item's Suppliers table (ERPNext's Item Supplier),
with ERPNext's own Supplier and Supplier Part Number. `apply_item_suppliers` runs on every install and
migrate of a site with ERPNext, and a second run saves nothing. It makes three Custom Fields:

- Item Supplier `supplier_part_name`: what the supplier calls the part (Odoo `product_name`).
- Item Supplier `min_order_qty`: the least that supplier sells in one order; 0 is no minimum (Odoo
  `supplierinfo.min_qty`). The ordering job raises a due part's quantity to it (see "Ordering").
- Item `supplier_part_numbers`, read-only: every Supplier Part Number of the table, once each, in row
  order, joined with ", ". The Item `validate` hook (`doc_events`) rebuilds it on every save, so a
  removed row loses its number. It is empty when no row has a number. Each install and migrate
  also writes it on every Item whose stored value differs from its rows, such as an Item made before
  this field existed. It writes only that field, with no save and no new modified time.

It also adds `supplier_part_numbers` to the Item's search fields (a Property Setter on `search_fields`),
so ERPNext's Item search (`item_query`, the Item link field) finds an Item by any supplier's number.
It reads the list the site has now, ERPNext's `item_name,description,item_group,customer_code` or the
one a user set in Customize Form, and adds only the one name. It removes none. It adds the name only
once: the site default `hub_erp_supplier_part_numbers_search_field_added` records that it did. A user
who then removes the name in Customize Form keeps it removed. Suppliers and numbers are
data: add Item Supplier rows by hand or with Data Import of Item.

## Barcodes

ERPNext's scan field (Scan Mode in a Pick List, or the barcode box of a Stock Entry or Delivery Note) finds an
Item Barcode, a Serial No, a Batch or a Warehouse. It never finds a plain item code. A bin is a Warehouse, so a
scanned bin name already works. A part needs an Item Barcode row. `apply_barcodes` runs on every install and
migrate of a site with ERPNext, and a second run saves nothing. It makes:

- Stock Settings `barcode_from_item_code`, a checkbox, **off**. Turn it on (Stock Settings, Item Defaults) and the
  Item `before_validate` hook gives a stock Item that has no barcode one Item Barcode equal to its item code, when
  it is saved. It leaves alone an Item that is not a stock Item, a template (Has Variants), and an Item that
  has a barcode already. If another Item already holds that code as its barcode, the save goes on with no new row,
  since ERPNext refuses a barcode two Items share. The row has a blank Barcode Type. ERPNext checks a code only
  when it has a type, and its types (EAN, UPC and so on) are number formats, which an item code does not follow.
  Turning the setting on later changes no Item until it is saved again; an Item made before can be filled once
  with a script (it is not part of this app).
  A renamed Item keeps its old Item Barcode row; add a row for the new code by hand.
- The Print Formats **Part Label** (Item: the item code as a Code 128 barcode, then the code and the item name) and
  **Bin Label** (Warehouse: the warehouse name as a Code 128 barcode, then the name). They use the same
  `<svg data-barcode-value>` tag as Frappe's Barcode field, so Frappe's print page draws them. They are made
  once, when missing: after the first run a site default `hub_erp_barcode_labels_made` records it, and a format a
  user edited, renamed or deleted is not touched or made again.

**Print many labels at once.** Open the Item list (or the Warehouse list), tick the rows, then Actions > Print.
Pick **Part Label** (or **Bin Label**) in "Print Format". Each row is one page, so a label printer prints one
label per row. Above 25 rows, tick "Background Print". Set the page size in Print Settings, or edit the
Print Format's CSS, to match the label stock.

## Ship queue

The ship queue is ERPNext's own Sales Order list, with a stage on each submitted order. People ship only orders whose
stock is **reserved** (ERPNext's Stock Reservation, Stock Settings > Stock Reservation), because reserved stock is held
for that order: no other order and no Pick List can take it. So a pick sheet printed from the Ready stage has its
stock. `apply_shipping` runs on every install and migrate of a site with ERPNext.

**The stages** (`shipping/stage.py`). Nobody sets a stage by hand; the hooks work it out again whenever what it reads
changes (`shipping/orders.py`). First match wins:

| Stage | Rule |
| --- | --- |
| (none) | Not submitted, Closed or Cancelled, or nothing left to ship (only non-stock lines) |
| On hold | ERPNext's own status On Hold: a person uses Status > Hold, and Status > Resume |
| Shipped | Every line delivered (`per_delivered` 100) |
| Picking | A draft Delivery Note has a line of the order |
| Ready | Every stock line still to ship is reserved (`stock_reserved_qty`). With "Allow part shipments", one reserved line is enough |
| Back ordered | The rest |

A person's other call is **Ship Priority** (`ship_priority`, a check that can change after submit): the order goes first
in its stage. In every stage the queue lists Ship Priority orders, then the oldest Delivery Date.

The stage is a stored, read-only field (`ship_stage`), because a list cannot filter for it: a filter on a child table
matches when *any* line matches, never when *every* line is reserved, and a draft Delivery Note is another DocType.
The sort key is the hidden `ship_queue_order`, since a list sorts by one field.

**The tabs.** Five list layouts of Sales Order for everyone, in the list's layout menu: "Ship queue: Ready",
"Ship queue: Back ordered", "Ship queue: Picking", "Ship queue: On hold" (each in queue order), and
"Ship queue: Shipped (7 days)". Shipped counts its 7 days from the order's last ship date (`last_shipped_on`, read
only): the posting date of its latest submitted Delivery Note, kept up to date with the stage. It does not count from
`modified`, so an edit or an invoice on an old order does not bring it back. The tabs are made once (site default
`hub_erp_ship_queue_layouts_made`), so a layout staff change or delete stays as they left it. The Ship Stage filter in the list's filter bar does the same for any stage.

**Print pick sheets** (packer). In "Ship queue: Ready", tick the orders, then Actions > Print pick sheets. For each
order still in Ready it makes one draft Delivery Note of its reserved stock, with ERPNext's own
`make_delivery_note(for_reserved_stock=1)`, so each line takes the warehouse (bin) its stock is reserved in. Then
"Open the PDF" prints them all in the **Pick Sheet** format: the order, the customer, and the lines bin by bin with a
box to tick, no prices. The orders move to Picking. Pick and pack, then open each draft Delivery Note, add the
tracking number and submit it: the order moves to Shipped, and ERPNext uses up the reservation.
ERPNext 16 refuses a Pick List for an order that has reserved stock (`create_pick_list` and the Pick List's
`before_submit`), so the pick sheet is the draft Delivery Note. The Pick Sheet format is made once (site default
`hub_erp_pick_sheet_made`).

**Reserve stock** (after a restock). Stock that arrives on a Purchase Receipt not made for a Sales Order reserves
nothing by itself. In "Ship queue: Back ordered", tick the orders, then Actions > Reserve stock. It runs ERPNext's own
Sales Order reserve on each order still in Back ordered, one at a time in queue order, so the first orders get the
stock first. The orders that are now fully reserved move to Ready. With "Allow part shipments", a partly reserved
order is already in Ready: tick it there too, and Reserve stock tops up its missing lines in the same queue order.
It needs the rights of ERPNext's Stock Reservation > Reserve (write on each Sales Order, create on Stock Reservation
Entry); an order you may not change is skipped with "no permission for this order". An order with a line ERPNext
will not reserve (its Reserve Stock box off, or a group warehouse) stays Back ordered, and with "Fill whole orders
first" Reserve stock skips it with "a line cannot be reserved". Both actions lock each order while they work on it,
so two people running them at once cannot pick or reserve one order twice.

**Two choices in Stock Settings**, right after "Auto Reserve Stock" (`shipping/settings.py`):

- **Ship Queue: Partly Reserved Orders**: "Ship whole orders only" (the default) or "Allow part shipments". With part
  shipments, a partly reserved order is Ready too, and its pick sheet carries only what is reserved. Changing it
  works out the stage of every open order again, in the background.
- **Ship Queue: Reserve Stock After a Restock**: "Fill whole orders first" (the default) skips an order whose missing
  lines the free stock cannot fully cover, so stock is not spread over orders that still cannot ship. "Spread in
  queue order" lets each order in turn take what it can, and an order that got nothing is skipped with "no free
  stock" or "a line cannot be reserved" (ERPNext's own "Allow Partial Reservation" still applies).

ERPNext reserves stock only in the warehouse of the order's line, never in a group warehouse. Keep each part's stock
in the warehouse its Sales Order lines use (the Item's default warehouse), or nothing gets reserved and every order
stays Back ordered.

## The company app's hooks

The company's own Frappe app sets these keys in its `hooks.py`. It also names `hub_erp` as a
required app, so `bench install-app <company app>` installs `hub_erp` first:

```python
required_apps = ["hub_erp"]

hub_erp_roles = ["Acme-Admin", "Acme-Staff", "Support Team"]
hub_erp_client_id = "acme-hub"
hub_erp_client_name = "Acme AI"
hub_erp_email_account = "Acme Outgoing"

hub_erp_company = {
	"company_name": "Acme Manufacturing",
	"company_abbr": "AM",
	"country": "United States",
	"currency": "USD",
	"time_zone": "America/Chicago",
	"language_code": "en",
}
hub_erp_setup_steps = ["acme_custom.parts.setup.run"]
hub_erp_module_access = {
	"All": ["Desk", "Contacts", "Communication", "Utilities"],
	"Sales User": ["Selling", "CRM", "FCRM"],
	"Stock User": ["Stock"],
	"System Manager": ["Setup", "Core", "Users", "Custom", "Acme Custom"],
}
hub_erp_first_name_usernames = True
hub_erp_external_apps = [
	{
		"app_id": "desk",
		"title": "Desk",
		"logo": "/assets/acme_custom/images/app_drawer/desk.svg",
		"url": "{hub_url}/signin?returnUrl=/v1/hub/desk/open",
		"roles": ["Support Team"],
	},
]
```

| Key | Kind | Used by | What it is |
| --- | --- | --- | --- |
| `hub_erp_roles` | list | `setup.apply` | The roles that may sign in to the Hub: the OAuth Client's allowed roles. `apply` makes each one the site lacks, with desk access. A role that is there, such as ERPNext's own `Support Team`, is left as it is |
| `hub_erp_client_id` | one value | `setup.apply` | The OAuth Client's name. It is the Hub's `Auth:Erp:ClientId` |
| `hub_erp_client_name` | one value | `setup.apply` | The OAuth Client's app name: the Hub's name |
| `hub_erp_email_account` | one value | `email.apply_email` with an SMTP host | The name of the outgoing Email Account |
| `hub_erp_company` | dict | `site_setup.run` | The setup wizard's answers: `company_name`, `company_abbr` (at most 10 characters), `country`, `currency`, `time_zone` and `language_code` (a Frappe language code such as `en`). All six are needed. Two more may be left out: `fiscal_year_start`, the month-day the fiscal year starts on (such as `04-01` for April to March; default `01-01`, a calendar year), and `chart_of_accounts`, an ERPNext chart name (default `Standard`) |
| `hub_erp_setup_steps` | list, in order | `site_setup.run` | The company app's own setup steps, as dotted paths. Each is a function that takes the environment (a mapping) and returns a line for the log, or None. They run after this app's steps (see "Site setup"). None: no company steps |
| `hub_erp_module_access` | dict of lists | `module_access` | Each role, and the modules it shows (the lines of each app's `modules.txt`). `All` lists the modules every user sees. List a module only System Manager should see under `System Manager`, so setup does not report it as unmapped. None: nothing here changes a user's modules (see "Module access") |
| `hub_erp_first_name_usernames` | `True` or `False` | `usernames` | `True`: a new user's username is their first name (see "Usernames"). None or `False`: Frappe's own usernames |
| `hub_erp_external_apps` | list of dicts, in order | `site_setup.run` | The apps the drawer opens in a frame inside ERPNext. Each dict has `app_id`, `title`, `logo`, `url` and `roles` (see "External apps"). None: no external apps |
| `hub_erp_service_history` | list of functions | `service` | Functions that add events to a unit's Service History: `service_history(serial_no)` returns a list of `HistoryEvent` (see "Service: installed base"). hub_erp's own sources are named under this key in its `hooks.py`; yours run with them. None: only those |
| `hub_erp_order_exclusions` | list of functions | `ordering` | Functions that leave parts out of the ordering job's drafts: each takes the list of due `OrderPart` once per run and returns the item codes to leave out (see "Ordering") |

Frappe gathers a hook key from every installed app, in install order. For a list key, this app takes
the values of every app together, each once; the setup steps and the external apps keep that order,
then each app's own order (an external app's `app_id` given twice stops setup). For a one-value key,
the last installed app wins, which is the company app. A dict key is read field by field: each field of `hub_erp_company` is the last installed app's,
and each role of `hub_erp_module_access` has the modules of every app together. Give a dict's lists
as lists, not sets. A function that needs a key that no app sets stops with
`Set <key> in the company app's hooks.py.` (for `hub_erp_company`, `Set <field>, ... in
hub_erp_company in the company app's hooks.py.`), before it changes anything.

Frappe's own hooks follow Frappe's rules:

- **`doc_events` all run.** This app's User `before_validate` gives the Person id and, with
  `hub_erp_first_name_usernames`, the username; its User `validate` sets the blocked modules; its Item
  `before_validate` gives the item-code barcode (when the Stock Settings checkbox is on); its Item
  `validate` fills `supplier_part_numbers` and the spec attribute rows, and checks their values. The
  company app may add its own handlers for User or Item; all run.
- **`boot_session`, `extend_bootinfo`, `after_migrate`, `before_request`, `before_job` and
  `app_include_js` all run,** this app's first, since the company app installs after it.
- **Templates: the last installed app wins.** This app's `templates/emails/login_with_email_link.html`
  replaces Frappe's. A company app that ships the same path replaces this app's. After a Frappe
  upgrade, compare it with Frappe's.
- **`override_whitelisted_methods` has one winner,** the app that loads last. This app owns these
  methods: `frappe.apps.get_apps` (`app_drawer.app_brands.get_branded_apps`),
  `erpnext_s3_integration.api.get_file` (`s3.private_files.get_file`) and
  `frappe.www.login.login_via_key` (`front_door.sign_in_link.login_via_key`). The company app must not
  override any of them. One that does replaces this app's function, so its own must call this app's
  function itself. To add a tile to the drawer, use `hub_erp_external_apps` instead.

## Site defaults

`hooks.py` runs `site_defaults.apply_site_defaults` as `after_install` and `after_migrate`, so there is
no step to run by hand. It changes two things, and a second run saves nothing:

- **No update pop-up.** System Settings `disable_system_update_notification` is set to on. Frappe
  then shows no "New updates are available" pop-up to System Managers
  (`frappe.utils.change_log.check_for_update`, the scheduler job). Only that one field is written,
  so this works on a new site before the setup wizard, when `language` and `time_zone` are still empty.
- **No "About" in CRM's menu.** Only when the `crm` app is installed: in FCRM Settings, the
  `dropdown_items` row with `name1` = `about` and `is_standard` set (CRM v1.87.0, `crm/hooks.py`
  `standard_dropdown_items`) gets its `hidden` box checked. Other rows are left as they are. With no
  CRM, or no such row, it does nothing and raises no error. CRM's own migrate keeps the box as set.
  When CRM is installed after hub_erp, the box is set on the next `bench migrate`.

A company that wants the pop-up, or CRM's "About", must not install hub_erp, or must undo the setting in
its own app after hub_erp's `after_migrate` (its hook runs later, since the company app installs after
hub_erp).

## Shop

The shop is Frappe's Webshop (the `webshop` app, which needs the `payments` app for its gateways), made ready to
sell parts. `hub_erp` names `payments` and `webshop` in `required_apps`, so `install-app hub_erp` installs them
first, and the ops kit's `apps.json` builds both into the image (`webshop` and `payments` on their `version-16`
branches). A site that had `hub_erp` before the image brought Webshop gets it from the ops kit's `migrate`
service (`install-app webshop`). `hooks.py` runs `shop.apply.apply_shop` as `after_install` and `after_migrate`
(and as a site setup step, after the purchasing defaults). It does nothing on a site without Webshop.

Customers have accounts and sign in with an email link, and a visitor can also check out as a guest (see
[Guest checkout](#guest-checkout)).
Tax and shipping are ERPNext's Tax Rules and Shipping Rules, and the payment gateway is a Payment Gateway
Account (PayPal Settings, Stripe Settings) that the company sets up. This app holds none of those, and no
gateway keys.

### Website Item search index (`shop/search_index.py`)

On the first install or migrate, a Property Setter turns `index_web_pages_for_search` off for Website Item only. Frappe
queues one `update_index_for_path` job per saved Website Item, so "Publish now" on a large catalog (about 9,000 items)
went over Frappe's 500-job queue limit and failed with QueueOverloaded. Other web pages keep the site search. The site
default `hub_erp_shop_search_index_off` records that it ran: a company that wants shop items in the site search turns the
box back on in Customize Form, and it stays.

### Guest checkout (`shop/guest/`)

A visitor adds to the cart and pays with an email, a name, a phone and an address, with no password. Webshop has no
guest checkout of its own (it sends a guest to the login page), and no free one exists for Frappe, so this is it.
The research is in the task notes; the decision is [ADR 0013](../../docs/adr/0013-guest-checkout-is-a-throwaway-shopper-user.md).

How it works, in the order the guest meets it:

1. **A guest adds to the cart.** `public/js/guest_checkout.js` calls `shopper.start`, the one guest-callable method
   that makes records. It makes a **shopper**: a Website User with a random address at `guest.invalid`, the Customer
   role, and the Customer and Contact that Webshop's own `get_party` makes, in the guest Customer Group. The browser
   is signed in as it, the page reloads and the item is added. From here the cart, the order page, the Pay button
   and the payment run as for any signed-in customer, so the two v16 payment fixes (`shop/payment.py`) and whichever
   Payment Gateway Account Webshop Settings names apply unchanged. No gateway is named in this app.
2. **Your details** (`details.py`). The cart page shows a card for the email, name, phone, optional company and the
   shipping (and billing) address. It writes them on the shopper's own Customer (`hub_erp_guest_email`), its
   Contact, and two Addresses, and sets them on the cart. **Nothing the guest types is looked up against an
   existing Customer, Contact or User**, so a stranger who types a dealer's email gets the guest price list and
   cannot see or change anything of the dealer's. An order from such an email stays on its own guest Customer.
3. **Place Order** (`checkout.py`, an override of Webshop's `place_order`). Signed-in customers get Webshop's method
   unchanged. A shopper's order also gets the guest's email as its contact email (so the Payment Request and the
   gateway see a real payer), a User for that email (no password, no welcome mail, so the email link works later), and
   an email with the order and its link. The page then goes straight to the Pay step in the same session: paying
   never depends on opening an email.
4. **Later** (`order_link.py`). The order page and the email carry `/guest-order?order=...&exp=...&_signature=...`,
   signed with Frappe's `get_signed_params` (HMAC-SHA512 with the site secret), and it expires after the number of days
   in Webshop Settings (60). The link signs no one in. A guest sees that one order, read-only (status, items,
   totals), and a Pay button while the order is unpaid and Webshop Settings has checkout on. The Pay button posts
   to `shop/payment.py` `pay_guest_order`, which checks the signature again and makes the Payment Request for that
   order only; after the payment the gateway comes back to the link. Someone signed in who may read the order goes
   to its order page. Someone signed in who may not stays signed in and is asked to sign out first, so a link from a
   stranger cannot swap their session. A bad, altered or expired link, or a signature for another order, says
   "invalid or has expired". The link is a bearer secret: anyone who holds it sees and can pay that one order, and
   nothing else of that guest or of any other customer.
5. **Sign in later** (`claim.py`). When someone signs in with the email link (the proof of the mailbox), the guest
   Customers that carry their email get them as a Portal User, so Webshop shows the guest orders in their account.
   The Customers are not merged.
6. **Clean-up** (`cleanup.py`, `daily`). A shopper older than 7 days with no order, no submitted Quotation, no Payment
   Request and a cart that has not changed is deleted with its cart, Addresses, Contact and Customer. The job reads
   past the shoppers it keeps, so shoppers that ordered never stop it; it deletes at most 200 a run.

**Before the cart: no Customer "Guest"** (`visitor_party.py`). A visitor who is not signed in is Frappe's user "Guest".
Webshop's `get_party` asks for its party to price a part and to show the cart, and on the first visit made a shared
Customer "Guest" with a Contact "Guest-Guest". `visitor_party.install` (a `before_request` and `before_job` hook) wraps
`get_party` so "Guest" gets a Customer that is never saved and has no name; the prices and the empty cart a visitor sees
do not change, and a shopper and every signed-in user get Webshop's own party. A site that made the Customer "Guest"
before keeps it. To remove it, delete the Contact "Guest-Guest" and then the Customer "Guest" in Desk (or with
`bench --site <site> console`: `frappe.delete_doc("Contact", "Guest-Guest")`, `frappe.delete_doc("Customer", "Guest")`,
`frappe.db.commit()`). ERPNext refuses to delete a Customer that a saved document names; disable that one instead.

Settings, on Webshop Settings (a "Guest checkout" section made on install and migrate; the box is on until someone
unticks it): **Allow Guest Checkout**, **Guest Customer Group** (empty keeps Webshop's Default Customer Group) and
**Guest Order Link Valid (Days)**. With the box off, or with Webshop off, a guest gets Webshop's login page.

Abuse limits, all Frappe's own: `shopper.start` 30 an hour per IP address, a guest's order 20 an hour per IP address
and 3 an hour per email, and Frappe's cap on new Users (`throttle_user_limit` in the site config, 60 an hour by
default). Past that cap a guest is sent to the login page; raise the number in the site config if the shop gets more
new guests an hour. The IP limits trust the address Frappe reads from the proxy's `X-Forwarded-For`, so the proxy must
set it to the real client address; the cap on new Users does not depend on it. There is no captcha. The guest's email
gets one mail per order, at most 3 an hour.

Known edges: an unpaid guest order is a Sales Order like any other unpaid Webshop order, and nothing here cancels it.
The new Customer of each guest session is not merged with the guest's earlier ones; merge them in Desk if you want one.

### Site defaults of the shop (`shop/defaults.py`)

Written once. A site default records that a group was applied (`hub_erp_shop_settings_applied`,
`hub_erp_shop_portal_menu_slimmed`), so a person who changes a value afterwards keeps the change.

| Group | Writes |
| --- | --- |
| Settings | Portal Settings `default_role` = `Customer` (only while empty); Website Settings `disable_signup` off, so a customer can make an account (Frappe ships it on); System Settings `login_with_email_link` on |
| Portal menu | Portal Settings' menu rows for Projects, Quotations, Issues, Timesheets and Material Request are ticked off. Orders, Invoices, Shipments, Addresses and the supplier rows stay. Frappe fills the menu in its migrate step, so a menu with no rows yet is slimmed by the next run |

### The shop look (`shop/theme.py`)

The Website Theme **Hub Shop**: a white page, a frosted white header, black pill buttons, soft grey cards, a
quiet footer and pure black as the one accent. It is a theme, so it is data a company can change; it is not
a custom page. Nothing in it names a company, a logo or a colour of one.

- The SCSS is in `shop/theme/overrides.scss` (Bootstrap variables, compiled before Bootstrap) and
  `shop/theme/custom.scss` (the rules). Each install and migrate writes the two files into the theme record, and
  saves the theme (Frappe compiles it on save) only when a file differs. Edit the files, not the record.
- The colours are four Color records (`Shop Black`, `Shop Ink`, `Shop Grey`, `Shop White`), made once. A
  company that wants another accent points the theme's Primary Color at its own Color record, or changes the
  record's value. This step never writes either back. The buttons, the checkboxes and the login page use
  `$primary`, so they follow. Frappe 16's login components reset `$primary` to its own near-black
  (`frappe/public/scss/espresso/_colors.scss:26`) after the theme's Primary Color is read, so `overrides.scss`
  keeps the Color's value in `$hub-primary` and `custom.scss` puts it back.
- Website Settings, "Website Theme" is set to Hub Shop only while it is empty or Frappe's "Standard". A theme a
  person chose stays.
- No Google Font: the theme's Google Font field is empty, because it makes each visitor's browser call
  `fonts.googleapis.com`. The font stack is the system's, then the Inter that Frappe bundles.
- Webshop's own stylesheet loads after the theme and reads Frappe's CSS variables (`--gray-100`,
  `--card-border-radius`, `--text-muted`, ...); `custom.scss` sets those, so Webshop's markup is not changed.
  Frappe 16's login components (`es-button`, `es-input`) load after the theme, so their rules use `!important`.
  Add to Cart draws a black icon on a black button unless `--icon-stroke` is white, which `custom.scss` sets.
- `public/js/shop_grid_view.js` (`web_include_js`) opens the product list as a grid: Webshop reads the view
  from the browser's `localStorage` and shows a list when nothing is stored
  (`webshop/www/all-products/index.js:8`). A visitor who picked a view keeps it.

### Paying on Frappe 16 (`shop/payment.py`)

Three of Webshop's steps fail for a customer on Frappe 16. All three are carried here as overrides. They are not
sent upstream: the captain decided the shop's payment code stays in Hub Core.

1. **The Pay button gives 403.** Webshop's order page links to ERPNext's `make_payment_request`
   (`webshop/templates/pages/order.html:41`). Since ERPNext commit `a5c83dd11e` (2026-02-16, "fix: better
   permissions on make payment request") the method needs the Create right on Payment Request and the Read
   right on the order (`erpnext/accounts/doctype/payment_request/payment_request.py:589-590`). A customer has
   neither: the Customer role has no Payment Request right, and customers see orders through the portal rule
   (`has_website_permission`), not through Desk rights. Desk read rights on Sales Order are not safe to give,
   since a customer could then read orders through the REST API.
   `hub_erp.shop.payment.make_payment_request` stands in for ERPNext's method
   (`override_whitelisted_methods`). A user who passes ERPNext's two checks gets ERPNext's method with all
   their arguments. Anyone else gets a Payment Request only for a Sales Order or Sales Invoice that the portal
   rule lets them read, made with raised rights, with these arguments and no others: `dt`, `dn`,
   `submit_doc=1`, `order_type="Shopping Cart"`, and `recipient_id` from the order's contact email (not from the
   caller; without it the gateway gets "Administrator" as the payer). A Purchase Order, which a supplier can read
   through the same rule, is refused.
2. **A paid order stays unpaid.** The gateway page calls the Payment Request's `on_payment_authorized` in the
   customer's session (`payments/templates/pages/stripe_checkout.py:71-85`, `make_payment`). Webshop's override
   calls `set_as_paid()` (`webshop/webshop/doctype/override_doctype/payment_request.py:39`), which makes a
   Payment Entry, and that needs account rights a customer lacks. The gateway wraps the call in `except
   Exception: frappe.log_error(...)` (`payments/payment_gateways/doctype/stripe_settings/stripe_settings.py:251-256`),
   so the card is charged, the customer sees "payment success", and the request stays "Requested" with no
   Payment Entry (frappe/payments issue 204). `hub_erp.shop.payment.PaymentRequest` extends Webshop's class
   (`override_doctype_class`) and runs `set_as_paid` with raised rights.
3. **A payment made while not signed in stays unpaid.** Webshop's `on_payment_authorized` returns at once for a Guest
   session (`webshop/webshop/doctype/override_doctype/payment_request.py:18-19`), and ERPNext 16's own Payment Request
   has no `on_payment_authorized`. So a customer who opens a Payment Request's email and pays without signing in is
   charged, sees the gateway's "Payment Success" page, and the request stays "Requested". `PaymentRequest` marks such
   a payment paid itself, with raised rights, for any Payment Request against a Sales Order: a guest's shop order
   (then it goes back to the order's signed link) and an order staff asked payment for with Create > Payment Request
   (then the gateway's success page stays, and its Continue goes to the home page). Only a gateway's callback calls
   `on_payment_authorized` (PayPal's `confirm_payment`, Stripe's and Braintree's `finalize_request`, Razorpay's), after
   the gateway confirmed the payment, with the status "Completed" (or "Authorized"); it is not a whitelisted method,
   so a request cannot call it. A Phone request (M-Pesa) is left to Webshop: its callback is not signed.

All three raise rights the way Webshop's `place_order` does: `system_permissions()`
(`webshop/webshop/shopping_cart/cart.py:25-48`, used at `:125`).

Frappe lets the app that comes last in the installed apps win a hook that two apps set, so Webshop's own
`Payment Request` class would win over this one on a site that got `hub_erp` first and Webshop later. Each
install and migrate puts `payments` and `webshop` just before `hub_erp` in that list when they are after it
(`shop/app_order.py`; Desk's "Update Hooks Resolution Order" button writes the same list). The other apps
keep their order.

### Search (`shop/search.py`)

Webshop finds a part by `like %term%` on its code, name and long description and lists the hits by ranking
(`webshop/webshop/product_data_engine/query.py:200-221`), so a part code may not be on the first page. Two calls
stand in for Webshop's (`override_whitelisted_methods`): the listing page's `get_product_filter_data` and the
search box's `search`. Each runs Webshop's call and puts the published part whose code is exactly the typed
text first (ignoring case). On the first page of a plain search (no category, field or attribute filter) that
does not hold the part, it is added at the front and every hit stays, so that page may hold one more part than
its length. A later page of a plain search drops the part, since the first page shows it. The part goes through
Webshop's own query, so its price, stock and cart state look like the rest.

A company app must not override `erpnext.accounts.doctype.payment_request.payment_request.make_payment_request`,
`webshop.webshop.api.get_product_filter_data` or `webshop.templates.pages.product_search.search`. One that does
replaces this app's function, so its own must call this app's.

### Finished good filter (`shop/finished_good_filter.py`)

The box on the left of the product list: a tree of finished goods. The levels are the company's choice (for example
Brand > Type > Model, or Item Group alone). A visitor opens a group, then the next, and ticks the finished goods they own. The list shows the parts that fit the ticked finished goods, the search box above the list
searches inside them, and with nothing ticked the list is every part. The list is always paged (Webshop's 24 a page),
and the box opens one level at a time (a page of 50 finished goods at the last level), so nothing loads whole.
The tick is kept in the address (`?field_filters={"finished_good": ["F63"]}`), so refresh, back and a shared link keep it.

The address key is `finished_good`.

Every word a shopper sees in the box, on a part's page and on the drawing page goes through `_()` or `__()`, so a company sets its own words (for example "machine" for "finished good") in ERPNext's Translation list, and the box title in the settings.
On a public page Frappe leaves the dictionary `__()` reads empty, so the first script of `web_include_js` is a page, `/shop_script_messages.js` (`www/shop_script_messages.js`, and `shop/script_messages.py`), that fills it for the visitor's language with the translated strings of the scripts after it. A new `__()` in one of those scripts needs nothing more.

**The page: Shop Finished Good Filter Settings** (System Manager; Setup > Settings > Shop Finished Good Filter). Tick **Enabled**, then fill:

| Field | What it is |
| --- | --- |
| Title | The title of the box |
| Levels | A table of Item fields, top to bottom, for example Brand, then Item Group. The finished good is the last level |
| Finished good filters | These say which Items are finished goods. They are in Frappe's own filter format, the one a list view and a Number Card save: a JSON list of `[doctype, fieldname, operator, value]`. **Set filters** opens Frappe's filter picker on Item. Every filter must pass. Any operator of the picker works. **descendants of (inclusive)** on a field that links to a tree, such as Item Group, takes the group and every group under it, at any depth. Shop Catalog Settings keeps its filters the same way |

Saving refuses a level that Item does not have or names twice, and filters that are not a list of filters, that read a field Item does not have, or that Item cannot run. With no filter, saving warns that every Item with a default BOM is a finished good. Enabled with no level is refused. No deploy is needed to change a brand.

A company app that wants a filter writes this page. It sets `enabled`, `title`, `levels` and `filters` (a JSON text of the list) and saves the page, so the checks above run.

Not enabled: the shop has no finished good filter. The page is Webshop's own and nothing is drawn. The
script still loads, but it changes nothing: the search box keeps Webshop's drop-down of ten parts, the paging is
Webshop's Prev and Next with no count, and the listing call answers what Webshop answers (with the exact-code-first
order of `shop/search.py`).

- **A finished good** is an Item that passes the filters and has a default, active, submitted BOM. The filters say what a
  finished good is, because a BOM does not: a parent part (a sub-assembly) has a BOM too. With no filters, every Item that has
  such a BOM is a finished good. **A part fits a finished good** when it is a line of that BOM. Nothing is copied and no job runs: the BOMs are read when a visitor ticks a finished good, so a BOM submitted a
  moment ago counts at once. Only the default BOM counts, so an older version kept as history adds no part.
  A part that is not published as a Website Item is not in the list, as in Webshop's own.
- **The call.** `get_product_filter_data` (`shop/search.py`, which stands in for Webshop's) first turns the ticked
  finished goods into `field_filters.item_code` (the parts that fit), then runs Webshop's own query, so its paging,
  price, stock and cart state stay Webshop's. A pick with no part on it lists nothing. With the finished good filter on,
  it adds `total_count`, the parts the whole search has, which the page shows as "1-24 of 193 parts". A pick of more than 100 finished goods reads
  the first 100.
- **Whitelisted, guest allowed** (the shop is public): `get_finished_good_nodes(path, query, start)` (one level, or a page
  of finished goods, or a find across the whole tree), `get_finished_good_names(codes)` (the chips) and
  `get_finished_goods_for_part(item_code, start)` (the "Fits N finished goods" list on a part's page, each a link that ticks that
  finished good; a finished good whose BOM holds the part on two lines counts once). The field names come from the Levels and filters of the settings page, and Frappe checks the filters; every value is a bound parameter.
- **Indexes.** Finished good to parts uses BOM `item`, then BOM Item `parent`. Part to finished goods uses BOM Item `item_code`,
  then the BOM. The one new index is BOM Item (`parent`, `item_code`), which holds the part code so the read stays inside the index (`shop/indexes.py`, with the Website Item index of the list). Measured with Spirit's data (30,850 Items, 734 finished goods, 106,978 BOM lines): 0.7 ms for
  the parts of one finished good, 13 ms for 50.
- **Multi-level BOMs** are not followed: a part counts only when it is a line of the finished good's own BOM. A company with
  sub-assemblies adds ERPNext's `BOM Explosion Item` rows to `parts_fitting`.
- **The script** (`public/js/shop_finished_good_filter.js`, `public/css/shop_finished_good_filter.css`, in `web_include_js` and
  `web_include_css`) asks `get_finished_good_nodes` first, and Webshop's list waits for the answer before it draws. Only
  when the answer is `enabled: true` does it draw the box, make the search box filter the list in place, write
  "1-24 of N parts" and add a button that opens the filter on a phone (Webshop hides the filters under 768 px and
  draws no button). On a part's page it adds "Fits N finished goods" (`get_finished_goods_for_part` answers none when the filter
  is off). With finished goods picked, it also puts the drawing cards above the list, and on a part's page the "See it on the
  drawing" links (`public/js/shop_drawing_cards.js`; see "Parts diagrams in the shop"). It adds to Webshop's `ProductView` and changes none of Webshop's files, and
  it uses the theme's CSS variables, so it changes no theme file.
- **Webshop updates.** The script changes four `ProductView` methods (`make`, `get_query_filters`,
  `change_route_with_filters`, `add_paging_section`), replaces `webshop.ProductSearch` and wraps `frappe.call` for the
  listing method. Webshop's `version-16` branch has no tags, so an update can break it without a notice. CI loads
  Webshop's newest `version-16` script with this one in headless Chrome, ticks a finished good and counts the cards
  (`browser-check/shop_finished_good_filter.check.mjs`). To run it: clone `frappe/webshop` (branch `version-16`), then
  `WEBSHOP_DIR=<clone> npm run check:shop` in this folder.
- **Not in it.** The tree stays closed after a reload (the chips still show the pick). There is no "tick the whole
  level". Every level sorts A to Z. The page cost of price and stock is Webshop's own (about 50 ms a part).

**Checking it on a site.** `shop/__tests__/test_live_finished_good_filter.py` makes finished goods, a disabled finished good, an older
BOM and published parts, and checks the tree, the parts of a finished good, the "fits" list and Webshop's listing call with
a pick: `bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_finished_good_filter`.

### The catalog rule (`shop/catalog_rule.py`)

Webshop lists an Item when it has a published Website Item, and nothing makes one except a person. The catalog rule
makes and publishes them from rows, so a company says which Items its shop sells. It is a Single,
**Shop Catalog Settings** (System Manager; Setup > Settings > Shop Catalog):

| Field | Does |
| --- | --- |
| Publish rows | The rows of the rule (below). An Item is listed when **any** row takes it. No rows: the rule is off, and nothing here runs |
| Only items with a price | For every row: an Item is listed only when it has an Item Price greater than zero in the Price List of Webshop Settings, with no Customer set, and valid today (Valid From empty or today or before, Valid Up To empty or today or after). Saving the settings is refused while Webshop Settings has no Price List |
| Website Warehouse | The warehouse whose stock the shop shows (a Link to Warehouse; a group warehouse is fine: the stock of the warehouses under it is added up, in one query for each part, see [Stock in a group warehouse](#stock-in-a-group-warehouse-shopgroup_stockpy)). The rule puts it on the Website Items it makes, and on a marked Website Item that has none. Empty: the rule sets no warehouse, as before |

Each row (the child table **Shop Catalog Row**) takes the Items that pass all of its tests. A test that is empty passes:

| Row field | Test |
| --- | --- |
| Row | A name for the people who read the list. The rule does not use it |
| Item groups | One Item Group on each line. The Item is in one of them or in a subgroup. Empty: any group, so the row then needs a filter |
| Only items matching (Set item filters) | The Item itself matches these filters |
| Only items in the BOM of items matching (Set BOM filters) | The Item is a line of the default, active, submitted BOM of an Item that matches these filters |

The two filters are Frappe's own filters, the ones a list view and a Number Card use. **Set item filters** and
**Set BOM filters** open that picker on Item (`frappe.ui.FilterGroup`), and the picks are saved in the row as a JSON
list of `[doctype, fieldname, operator, value]`. They are not about brands or machines: a filter may use any Item
field, a custom field too, and a table of Item (such as Item Default). Frappe makes every value a bound parameter. The
settings refuse a save when a filter reads a field Item does not have, or when Item cannot run it (an unknown
operator, say), and when a row has no Item Group and no filter (it would list every Item), names a group twice, or
names a group that does not exist. A BOM filter takes the BOM lines the same way the finished good filter does (see
"Finished good filter"): only a default, active, submitted BOM counts, and a BOM of another version, or one that is not
submitted, takes nothing.

Example for a company that sells the parts and the machines of two brands: a row **Parts** with Item groups `Spare
Parts` and the BOM filter *Brand in Spirit, Xterra*; and a row **Machines** with the Item groups of the machine types
(`Treadmills`, `Bikes`, one on each line) and the item filter *Brand in Spirit, Xterra* and *Disabled = No*. A
different company could say "the Items whose Species is a mammal that swims in the ocean" in the same way, with a
custom field.

An Item is **in the rule** when it is enabled, any row takes it, and, with the price box ticked, it has that price.
Webshop's Website Item is the same record a person makes by hand, so the rule marks the
ones it makes with a Custom Field on Website Item, **Published by the catalog rule** (`published_by_catalog_rule`).
It changes only marked Website Items:

| The Item | Its Website Item | The rule |
| --- | --- | --- |
| in the rule | none | makes it with the mark, published (Webshop's `make_website_item`) |
| in the rule | marked, unpublished | publishes it |
| not in the rule | marked, published | unpublishes it |
| any | not marked: a person made it | nothing. It stays as the person left it, listed or hidden |

It **never deletes** a Website Item. A Website Item that a person made is never published or unpublished by the
rule, whether its Item is in the rule or not. A person takes a marked Website Item over by unticking its mark.
Turning the rule off (deleting every row) does nothing to the Website Items it made: they stay listed until a person
unpublishes them, or a row is added again.

**Why the Website Warehouse.** With *Show Stock Availability* on and *Allow items not in stock* off (Webshop
Settings), Webshop reads the stock of the Website Item's own `website_warehouse`. A Website Item with none reads "Out of
stock", and its page has no **Add to Cart**, whatever is on hand. Set the Website Warehouse once here, instead of on
every Website Item. The rule fills it only when the Website Item is marked and has none: a warehouse that is already
there stays, and a Website Item that a person made is never touched. It fills it on save and on **Publish now**, so
after you set the field, press **Publish now** to fill the Website Items the rule made before. Its message counts
them as "warehouse set".

Webshop already unpublishes the Website Item of an Item that is disabled, and publishes it again when the Item is
enabled (`webshop/webshop/crud_events/item/update_website_item.py`), whatever the rule says. The rule's own hook runs
after Webshop's, so a marked Website Item whose Item is enabled again out of the rule is unpublished again.

When it runs:

- **Item saved** (hook `on_update` on Item): the one Item is brought to the rule. A person who moves an Item out of a
  listed group unpublishes its Website Item (the record stays); a new Item in a listed group is listed. A part with a
  BOM filter is tested against the BOMs it is on, so it reads little. The BOMs and the parent Items are read when the
  part is saved or on "Publish now": a change to a BOM, or to an Item that a BOM filter matches (a machine that
  changes brand), reaches its parts at the next of those two.
- **Item Price saved or deleted** (hooks `on_update` and `after_delete` on Item Price): only for a price in the
  Price List of Webshop Settings, and only while the rule is on. With the price box ticked, a first price lists the
  Item, and a price set to zero or deleted unpublishes it. A price that starts or ends on a date has no save on that
  day, so the Item changes on the next save or "Publish now".
- **Publish now** (the button on the settings, a background job on the long queue): every Item, with a count of
  Website Items published (made or published again), unpublished, and given the Website Warehouse (a marked Website
  Item that had none and needed nothing else). It commits every 100 Items, so a stopped run
  keeps its progress and the next run finishes it; a second run changes nothing. An Item that fails is rolled back,
  goes to the Error Log and is counted, and the run goes on to the next Item. The settings must be saved first: the
  job reads the saved rule. The counts go in a message to the person who pressed the button. With a failed Item, the
  message is an orange warning that says how many failed. A run of 200 Items took 3 seconds on a test site, so a shop
  of 11,000 parts takes a few minutes.

A failure in the save hooks goes to the Error Log and never stops a person saving an Item or a price. Nothing runs
during an install, a migrate or a patch. The rule does not change what Webshop does with the Item Group's own "Show in
Website" box. It does not change the shop's own filters either, which are Webshop's, and the finished good filter (see
"Finished good filter") is its own change.

A row whose Item Groups are all gone from the site takes no Item, and does not turn the rule off.

**Checking it on a site.** `shop/__tests__/test_live_catalog_rule.py` makes groups, Items, brands, machines with a BOM
and prices, and checks the rows, both filters, the price check, the settings' refusals and the job's message:
`bench --site erp run-tests --module hub_erp.shop.__tests__.test_live_catalog_rule`.

### Stock in a group warehouse (`shop/group_stock.py`)

For a group warehouse, Webshop reads the stock of each warehouse under the group with its own query
(`webshop/webshop/utils/product.py` `get_web_item_qty_in_stock`), and the product list does that twice for each part:
once for the price and stock, once for the "in stock" mark (`webshop/templates/pages/wishlist.py`
`get_stock_availability`). With a group of 2,039 bin locations that was about 4,080 queries for each part, and the
first page of 24 parts ran past the 120-second time-out, so the list stayed empty. `hooks.py` runs
`shop.group_stock.install` in `before_request` and `before_job`. It wraps both Webshop functions so that a group
warehouse is read in one query for each, over every warehouse inside the group in the warehouse tree (the group
included, as ERPNext's `get_child_warehouses`). The sales UOM's conversion factor and the expired batches are taken
into account as Webshop does. A warehouse that is not a group goes to Webshop's own function, unchanged.
The product list reads the "in stock" mark of a whole page at once now (next section), and reads Webshop's stock
function only for a product bundle's parts.

### The product list's speed (`shop/listing.py`)

Webshop's listing call (`webshop.webshop.api.get_product_filter_data`, which `shop/search.py` runs) builds a page
with `ProductQuery` (`webshop/webshop/product_data_engine/query.py`). On Spirit's shop (9,083 published parts) the
call took about 2.4 seconds for the first page, for two reasons:

- **The count.** `query_items` reads the name of every part the filters take, from the page's start to the end, and
  counts them in Python: 9,083 rows for the first page, about 1.7 of the 2.4 seconds. A later page reads fewer rows,
  so the last page took 0.7 seconds.
- **The parts.** `add_display_details` works out each of the page's 24 parts on its own: Webshop's
  `get_product_info_for_website` (the party and the price list, the price, the stock, the UOMs), then the "in stock"
  mark (the stock again), then the wishlist. About 13 queries for each part, about 0.5 seconds for a page.

The Item Explorer has neither: it counts its rows with one `count`, and it reads the stock, prices and pictures of a
page in one query for each, for all the rows of the page at once.

`hooks.py` runs `shop.listing.install` in `before_request` and `before_job`. It puts a subclass of `ProductQuery`
where Webshop's listing call makes one, with those two steps changed and nothing else:

- The count is `count(*)` over Webshop's own query (the same filters, order and start), so the database counts the
  same rows and sends one.
- The party and the price list are read once for the page, in Webshop's order, and each part gets ERPNext's
  `get_price` with them, as `get_product_info_for_website` gives it. The list uses only the price of that answer, so
  its stock and UOMs are no longer read. The price stays ERPNext's, part by part: a Pricing Rule may be for one part,
  its group or its brand.
- The "in stock" mark is one query for the page for each Website Warehouse, over the Bins of the warehouse and, for a
  group, of every warehouse under it (as [Stock in a group warehouse](#stock-in-a-group-warehouse-shopgroup_stockpy)).
  A part on back order is not in stock; a part that is not a stock item is in stock, or with a warehouse gets
  Webshop's own answer (a product bundle's parts). The wishlist is one query.

The parts, their order, their prices, the marks and the count are Webshop's. A page of 24 parts runs about 100
queries instead of about 320, and the count sends one row instead of 9,083. `shop/__tests__/test_live_listing.py`
runs Webshop's listing call with both queries on a test site and checks the answers are the same.

## Spec attributes

A part has descriptive values, such as a size or a color, that make no variants. ERPNext's Item `attributes`
table is the variant table: it is shown only for a template or a variant, and it is locked once stock exists.
So hub_erp adds its own tables and reuses ERPNext's Item Attribute for the attributes and their values.
`apply_spec_attributes` makes them on every install and migrate of a site with ERPNext; a second run changes
nothing. Item's `attributes` table is not touched.

- **Item** `spec_attributes` (Item Spec Attribute: `attribute`, a Link to Item Attribute, and
  `attribute_value`), at the end of the Details tab, after the description.
- **Item Group** `spec_attributes` (Item Group Spec Attribute: `attribute`): the attributes the Items of the
  group, and of its sub-groups, are expected to have. It is a setting. Nothing is listed until a user lists it.

On every Item save (`validate`):

1. The Item gets an empty row for each attribute listed on its Item Group or on a group above it that the Item
   has no row for. A row is never removed: a row a user typed, and a row left by a move to another group, stay.
2. Each row with a value is checked with ERPNext's own checks for a variant (`item_variant.py`): a numeric
   Item Attribute needs a number inside its range and increment (`validate_is_incremental`); any other needs a
   value of its list (`validate_item_attribute_value`). A numeric value that is not a number is refused, and a
   number is saved in one form (`4.0` and `04` are saved as `4`), so the report finds equal numbers. A row with
   no value passes, and so does any listed value when Item Variant Settings allows renaming attribute values.
   These checks do not look at stock, so an Item with stock can still change its values.

The Query Report **Same Spec Items** (module Hub ERP, in `hub_erp/report/`) takes an Item and lists the other
enabled Items of the same Item Group that have the same attribute values: the same set of attributes with a
value, and the same value for each. A row with no value counts as not set. It is the finder for parts that
may be merged. An Item with no value in any row has no match.

## Typed attachments

Any document can hold files of different kinds, such as an owner's manual, a spec sheet and a photo on an
Item. ERPNext has no kind for an attachment, so hub_erp adds one to Frappe's own File record. A File already
points at its document with `attached_to_doctype`, `attached_to_name` and `attached_to_field`
(`frappe/core/doctype/file/file.json`), and the form sidebar lists a document's files by the first two
(`frappe.desk.form.load.get_attachments`). So this works for every DocType, and no new record links a file to
a document. `apply_typed_attachments` runs on every install and migrate; a second run saves nothing.

- File `document_type`: a Link to `File Document Type`. It is a list column and a list filter.
- File `file_language`: a Link to Frappe's Language, labelled Language. It is a list filter. Blank means the file
  is not in one language. It is not named `language` because Frappe fills a new record's field of that name from
  the user's language default, so every new File would say `en`.
- `File Document Type` (module Hub ERP) is the list of kinds. Its name is the kind. System Manager has full
  rights, a Desk User may read, add and rename a kind. Website users cannot read it. A site starts with Owner manual,
  Service manual, Spec sheet, Photo, Drawing, Certificate, Safety data sheet, Contract and Proof of purchase (the
  receipt the Register dialog attaches), made once: a kind staff delete or rename is not made again. A site made
  before the last four gets only those four, once; a site that has the first eight gets only Proof of purchase.
  Add a kind in the list, or with the "+ Create a new File Document Type" row of the `document_type` field.
- The form sidebar's "Attach File" opens a small dialog first, with Document Type and Language, then Frappe's
  own uploader. Both are optional. Each file the uploader saves gets the two values (written to the File right
  after it is saved, because Frappe's upload call keeps only the fields it knows). Several files picked at
  once all get the same two values. A file attached to an Attach field, or dropped on the form, skips the
  dialog; open its File record to set the kind.
- Find files by kind with the File list: filter by Document Type, Language, or Attached To Doctype.

The kinds are internal. Nothing lists them on the website and nothing is shown to a web visitor. A company's
own kinds go in the list as data, not in this app.

## Item Explorer

The screen was called "Parts Explorer" before. It is the Item Explorer everywhere now: the page `item-explorer`, the Python
package `item_explorer/` and `public/js/item_explorer/`. The settings DocType is **Item Explorer Settings**. The old route `/app/parts-explorer`, the old hook and the old DocType name are gone, with no alias. The hook `hub_erp_item_explorer_filters` that replaced the old one is gone too: the text boxes under the column headings do its work (see "Filters under the column headings"); a company's `hooks.py` that still names it is ignored.

A parts grid in place of a report for each question. It is a Desk page, **Item Explorer** (`/app/item-explorer`,
module Hub ERP). The code is in `item_explorer/`: one row builder behind the whitelisted calls
(`item_explorer/api.py`): `get_page`, `get_columns` and `get_children` for the page's grid, which loads more rows as
the user scrolls (see "Paged rows"). The page shows in the Stock sidebar (see "Where the screens are"). The page replaced a Script Report of the
same name.

**The page.** `hub_erp/page/item_explorer/` has Desk's own page head and filter controls (Item Group,
Warehouse, BOM, Compare with, Show unchanged, Show disabled). Under them is a Vue grid (`public/js/item_explorer.bundle.js`,
`public/js/item_explorer/`) built on TanStack Table, Virtual and Query. Its paging, filter boxes, sort, picks and Picked tray
are in `public/js/explorer_grid/`, which the Contractor Explorer uses too. It draws only the rows on screen, asks the server
for the next page when the user scrolls near the end of what it has, opens a row (a machine, a part with its own BOM, a
part with alternatives) with `get_children`, and keeps every answer it has read: going back to a filter, a sort or an open
row seen before asks the server nothing (Refresh forgets them). A column header sorts on the server, for the Item's own
columns (see "Paged rows"). The user drags the right edge of a heading to make its column wider or narrower. The grid is styled with Desk's own CSS variables, so it follows light and dark mode. It
does not use Frappe UI.

- **Picking parts.** The first column of the grid is a tick box. A part is picked once, whichever row of it was ticked,
  and every row of that part shows the tick; the picks are kept by item code, outside the rows, so they stay across
  scrolling, paging, a sort, a filter change and Refresh. The **Picked** tray (`explorer_grid/PickedTray.vue`) sits under
  the grid, as wide as it, so the grid keeps its whole width: a bar with the count ("5 picked"), the stock warnings,
  **Clear**, **Show picks** and **Make**, and over the bar, when **Show picks** (or a warning) opens it, a sheet that lists
  each pick in full: Item, Item Name, the quantity to type, the stock UOM, Available, and a button to take it out. A pick
  that stands for another part has an **Alt** mark (hover: `alternative for <part>`). The user drags the sheet's top edge
  to make it taller or shorter; the grid gets shorter or taller by as much. A part is first picked with its BOM quantity
  in the part's stock UOM; an alternative takes the quantity of the line it stands for; a part with no BOM line starts
  at 1. The bar's **Make** menu (Sales Order, Material Request, Purchase Order; on the page only)
  opens a new order with the picks, through `public/js/item_explorer/add_to_table.js`: each part goes in through
  ERPNext's own `item_code` trigger (the price, warehouse and the rest fill in as when a person types the part), then
  its row's UOM is set to the stock UOM and the quantity written, so the Item's Sales UOM or Purchase UOM does not turn
  a tray quantity of 10 Nos into 10 Boxes. A Sales Order asks for the Customer first. A quantity of 0 or less is
  refused, and a part that is on two rows of the order is left alone and named. `hub_erp.item_explorer.make_order` is on
  the bundle for a page that picks parts. `hub_erp.item_explorer.add_to_table(frm, picks, {table_field, uom_field})` fills a form's
  table (a table with no UOM passes `uom_field: null`), and `hub_erp.item_explorer.pick({...})` opens the explorer in a dialog for the
  case's item picker (see "Service: the pickers of the case").
- **Rows per call** (page menu) is the user's page size. It is a user setting (`item-explorer`, `page_size`), 100 until
  the user sets one, and the site's **Max rows per call** is the most it can be.
- **The Drawing pane.** When the chosen BOM has an Exploded View (`hub_erp.exploded_view.api.drawings_for_bom`: a drawing
  of that item whose BOM is the chosen one), a **Drawing** button appears in the page head, as on the BOM form: one drawing
  is a plain button, several are a group of buttons, one for each, and the one in the pane is marked. The button opens the viewer (`hub_erp.exploded_view.mount`,
  see "The viewer") beside the grid and the same button closes it again (a group has **Hide drawing**); the pane's own header
  has the same close button and a link to the full-page viewer. A blue "This BOM has a drawing" hint stands beside the
  button until the user has opened a drawing once (user setting `drawing_seen`). In a list of all Items, a machine row whose
  default BOM has a drawing (and a BOM line whose sub-BOM has one) has a drawing icon after its BOM pill: a click chooses
  that BOM and opens its first drawing (`Row.drawing`, set by `exploded_view.parts.boms_with_drawing` for the whole page in
  a few queries). The line above the grid holds only what a compare says, or that a compare needs a BOM.
  A new BOM closes the pane. A link opens it with `frappe.set_route("item-explorer", {bom: "...", drawing: "<Exploded
  View>"})`. The pane and the grid are joined by the BOM Item row: the viewer's lines (`get_view`, joined by the BOM Item
  field of Exploded View Settings) and the grid's rows both carry the name of their BOM Item row (`bom_item`). The rules are
  in `public/js/item_explorer/drawing_link.js`, the DOM in `drawing_pane.js`.
  - *Click a callout:* the grid rows of that callout's lines are highlighted (blue, with a bar on the left) and the grid
    scrolls to the first. A row that is not loaded yet is looked for: the grid reads the next pages until it comes. When it
    has all its rows and none is the part (text under a column heading, or an Item Group, hides it), the note above the drawing says so.
    When a next page fails to load, the grid stops looking and the note says the same.
  - *Tick a row:* the drawing flies to the row's callout and the row stays where it is. A row that has no callout on this
    drawing (an Item listed alone, an alternative, a line of a sub-BOM) says so in the note. When a number is drawn in
    several places, the drawing flies to the first.
  - *Add from the drawing:* the panel's **Add to Picked** under each BOM line puts the part in the Picked tray, with
    the line's BOM quantity in the part's stock UOM, as a tick on its row would; the button then reads
    **Picked** and is off, also after the tray takes the part out (it turns on again). The part's row shows the tick.
  The pane needs the right to read Exploded Views; without it the button and the icons never show.
- The page opens with its controls filled from `frappe.route_options` (`frappe.set_route("item-explorer", {bom: "..."})`,
  or a link to `/app/item-explorer?bom=...&compare_with=...`). All of them are set before the grid asks the server, so it
  asks once.
- The pure logic (the order of the rows, the cache keys, when to ask for the next page, the columns) is in plain
  JavaScript with tests: `npm test` in `erp-app/hub_erp` (Vitest).
- **Build.** The bundle imports `@tanstack/vue-table`, `@tanstack/vue-virtual` and `@tanstack/vue-query`, pinned in
  `package.json` and `package-lock.json`. Vue is Frappe's own copy (`frappe/node_modules`, 3.3.x), so `package.json`
  does not list it, and `.npmrc` stops npm from installing a second one as a peer. TanStack Query's build uses
  `for await`, which Frappe's default es2017 target can not compile, so hub_erp is built with `ESBUILD_TARGET=es2020`
  (every browser Frappe v16 supports runs it). Frappe installs an app's npm packages only when the app has a build script,
  so the image installs them itself (see "Install it in the ERPNext image").

**Alternative in stock.** When a part is short, the grid and the Picked tray point to an alternative that has stock, so
the order need not go on backorder. Hub Core decides nothing for the user: it never swaps a part by itself. A part's
alternatives are ERPNext's Item Alternative, as the grid's Alt rows show them (from the part to its alternative, and back
only when Two-way is ticked); a disabled Item is never offered, also with Show disabled. Stock is Available (Stock -
Reserved), in the warehouse of the stock columns. Each row (`Row.alternatives_in_stock`) carries the part's alternatives
with Available above 0, the most first, as `{item_code, item_name, stock_uom, available}`; they are read with the page's
other stock, in the same query. The rules are in `public/js/item_explorer/stock_hint.js`. There is no setting: a site
with no Item Alternative never sees a hint.

- *In the grid:* a part whose Available is below its line's quantity (1 for a part listed with no BOM line), with an
  alternative in stock, has a yellow **Out of stock: use alt** mark in the Item column (**Only 3 available: use alt** when
  it has some). A click opens the row and highlights the alternative row with the most stock, one in the part's UOM
  first. A part with enough shows nothing, and an alternative's own row has no mark.
- *In the tray:* under a pick its Available cannot fill, one line. When an alternative has the whole quantity: "Out of
  stock: alt BOLT-SS has 12 available." and **Swap to BOLT-SS**, which puts the alternative in the pick's place with
  the same quantity and an **Alt** mark; **Undo** puts the part back until the picks change again. When the alternative
  with the most has only part of it: "Out of stock: alt BOLT-SS has only 12 of 20." and **Backorder: 20**, with no
  Swap. When only alternatives in another UOM have stock (Item Alternative has no conversion): "Out of stock: alt BOLT-BX
  has 20 Box available." and **Backorder: 4**, with no Swap. When no alternative has any: "Out of stock. No alternative
  in stock." and **Backorder: 1**. An alternative in the pick's UOM comes first. An alternative that is picked already is
  not offered. A part picked from the drawing has no stock on it, so it has no hint.
- *In the bar:* a yellow "1 out of stock: use alt" counts the picks an alternative can help, and a red "1 backorder" the
  ones none can; a click opens the sheet.

**Filters** (the filter bar):

- **BOM** finds a BOM by its item code, item name, BOM number or the day it was made (`2026`, `2026-10`,
  `2026-10-15`; several words must all match). Each choice reads `F63 Sole F63 · v002 · 2026-10-15 · Default`: ERPNext's
  BOM has no date field, so the grid shows the **Version** (the number in ERPNext's name `BOM-<item>-<NNN>`; an amended
  BOM is `001 (amended 1)`), **Created** (the BOM's `creation` day) and **State** (Default, Active, Inactive, Draft or
  Cancelled). Each item's BOMs are listed newest Created first: Created is always right, even for a BOM that was renamed.
  Only submitted BOMs are listed.
- **Item Group** takes the group and every group under it, so "Machines" finds every kind of machine.
- **Warehouse**: stock is counted in it and the warehouses under it. Blank: the Buying Settings stock warehouse; with
  none set, every warehouse. The note above the grid says which.
- **Text under a column heading** (Item, Item Name, and the text fields of BOM Item such as Dyaco No.): see "Filters under
  the column headings" below.
- **Compare with** and **Show unchanged**: see "Compare two BOMs" below.
- **Show disabled** (off, as in the Item list).

With a **BOM chosen** the grid lists its lines, and under a line with a sub-BOM, that BOM's lines, at every level, with
the quantity multiplied down (as ERPNext's BOM Explorer does). Item Group and the text under the column headings keep a line
that passes, and the rows above it. With **no BOM**, it lists the Items of the Item Group and the text under Item and Item Name; an Item with a
default BOM is a *machine* and its row opens to that BOM. With nothing chosen, `get_page` lists every Item,
a page at a time, at most the site's **Max rows per call** (see "Paged rows") in one call.

**Compare two BOMs.** Choose a BOM, then a second one in **Compare with** (or press **Compare with previous version**
above the grid). The grid then shows what changed *from* the second BOM *to* the first, in the same columns, with a
**Change** column first. ERPNext's own `get_bom_diff` (the BOM Comparison Tool's call) says what differs; the grid
reads each line's values from the two BOMs themselves. A compare is paged like any list (the user's page size, cut to
the site's **Max rows per call**; the next page comes as the user scrolls, with stock worked out for that page only). It
keeps the order below across pages, and is not sorted by a column header.

| Change | Is | Looks like |
| --- | --- | --- |
| `added` | A part only the chosen BOM has | Green row |
| `removed` | A part only the other BOM has. The row is that BOM's line, and still shows the part's stock | Red row, struck through, stock plain |
| `changed` | A part both have, with a field that differs | The cells that changed are amber and read `old → new`. Hover the Change cell for every field that changed, also the ones with no column (Amount, Rate) |
| blank | The same in both | Plain; listed after the others, and only with **Show unchanged** |

Above the grid, a chip for each kind (`+3 added`, `−1 removed`, `~2 changed`) shows only that kind; a second click shows all
again. The server counts the chips over all pages (`changes` in `get_page`, with `unchanged` too), so they are right
before every page is loaded; a picked chip loads the pages that hold its kind. A note lists the fields of the BOM itself that differ (quantity, costs and so on), closed until opened. Item Group
and the text under the column headings cut the lines of a compare as they cut any lines; when they cut all of them, the grid
says that no line that passes the filters differs.

The previous version of a BOM is the same item's newest *submitted* BOM that was made before it, by its Created time (not
the number in its name; two BOMs made at the same moment go by name). When the chosen BOM changes, **Compare with** starts
over at the previous version of the new BOM. A saved **BOM** form has a **Compare with previous version** button that
opens the page this way. Limits: ERPNext matches lines on the item code, so a part listed twice in one BOM is diffed
against the last line of the other BOM that has the part (the line that changed is the one marked); and a compare reads
the two BOMs' own lines, so it does not open their sub-BOMs. Comparing needs read permission on both BOMs.

**Columns**: Item, Item Name, every BOM Item field that is **In List View** (a field a company adds to BOM Item shows with
no code here; Customize Form turns one off), Qty, the company's money columns (see "Money columns" below), Item Group, UOM,
Brand, then:

| Column | Is | From ERPNext |
| --- | --- | --- |
| Stock | What is on the shelf | Bin `actual_qty` |
| Reserved | Customer Sales Orders not yet delivered | Bin `reserved_qty`: submitted orders, not on hold or closed, undelivered quantity |
| Backorder | Customer orders that stock on hand cannot fill now | `max(0, Reserved - Stock)` |
| Available | Stock not promised to a customer; negative when short | `Stock - Reserved` |
| On Order | Ordered from suppliers, not yet received | Bin `ordered_qty`: submitted Purchase Orders; drafts and Material Requests are not counted |

All are summed over the warehouse and the warehouses under it. **Attachments** shows the files attached to the Item, and
its image when it is not one of them, the way a Monday CRM File column does: a small picture for each image and a small
icon with the extension for any other file, up to three, then `+N` for the rest. The small picture is the File's
`thumbnail_url`, made when the picture is attached (see "Item picture thumbnails"); a picture that has none yet shows the
icon, and the grid never loads the full picture. A click on a picture, another file or `+N` opens a viewer over the page
(`FileViewer.vue`) with arrows (and the left and right keys) through all the Item's files, Escape to close; pictures show
large, other files show the name with Open and Download. The viewer opens on the row's files at once and swaps in the whole
list from the whitelisted call `get_files(item_code)`, which needs read permission on the Item. The server sends the first
three files of each row (`attachments`: `url`, `name`, `image`, `src`) and how many there are in all
(`attachment_count`). A row has no Status, Alternatives or BOM column: a machine row carries a **BOM** mark and an
alternative an **Alt** mark in the Item column, and an arrow opens a row that has a sub-BOM or alternatives.

### Item picture thumbnails

`item_explorer/thumbnails.py`. The File hook `after_insert` queues a background job (short queue, after the commit, so an
upload never waits) for a raster picture (not SVG) attached to an Item, including the Item's own image. The job reads the
bytes, shrinks them to fit 128 px (JPEG, or PNG when the picture has see-through parts), writes `<hash>_small.jpg` (or
`.png`; the hash is of the File's id) and sets `File.thumbnail_url`. The small file has the same scope as the original.

- **S3.** Frappe's `make_thumbnail` cannot read a `/s3/` picture, so the job reads the bytes with the S3 app's
  `S3Client().download_as_stream`. It does not use `File.get_content`, which turns bytes that decode as text into a string.
- **Public pictures.** The small file is `public/files/<hash>_small.jpg`, as Frappe's own `File.make_thumbnail` does, not in
  S3: `/files/...` is served by the web server with no redirect and no presigned link, which is the point of a grid
  thumbnail. Frappe deletes it with the File.
- **Private pictures** (`is_private`, `/private/files/...` or a private S3 key). The small file is
  `private/files/<hash>_small.jpg`. Frappe serves `/private/files/` only for a File with that exact `file_url`, so
  `thumbnail_url` is `/api/method/hub_erp.item_explorer.api.get_thumbnail?file=<File>`. That call refuses Guest and any user
  who may not read the File, and sends the small file to the others (the grid's `<img>` sends the session cookie). The
  File hook `on_trash` deletes the small file, which Frappe's own delete cannot find.
- **A File that turns private or public.** The File hook `on_update` deletes the small file in the old scope, clears
  `thumbnail_url` and queues the job again, so the small file is made in the new scope. It does the same for the
  Item pictures with the same `content_hash`: Frappe moves them with the File, with no hook of their own.
- The site's volume must be shared by the web and worker containers (it is in frappe_docker).
- `make_thumbnail(file_name, force=False)` is plain, so a script can call it for pictures that were attached before.
  Nothing in the app does that on its own.

The BOM Item fields **Rate** and **Amount** have no column in the generic grid: a BOM line's rate is not a part's price.
A company that wants prices adds money columns.

**Money columns.** **Item Explorer Settings** has a table, **Money columns**: each row is a **Column** (the heading), a
**Price from**, for a Price List the **Price List**, and **Roles** (optional, one role per line). The grid shows the columns right after Qty, on every row: the top
rows, the lines of a BOM, the lines under an opened row, and alternatives. With no rows there is no money column (the
generic grid has none).

| Price from | The value of a part |
| --- | --- |
| Price List | The part's **Item Price** in that Price List: for no one Customer or Supplier or Batch, in the part's stock UOM (or with no UOM), valid today. When two are valid, the one with the later *Valid From* wins. The column is in the Price List's currency. A part with no such price is blank |
| Valuation Rate | The part's stock valuation rate from its **Bins** in the warehouse the stock columns count (the chosen warehouse and the warehouses under it, else every warehouse), weighted by each Bin's actual qty. With no stock (the actual qty adds up to 0) it is the plain average of the Bins' valuation rates. No Bin, or 0, is blank. The Item's own Valuation Rate field is not read. The column is in the site's default currency |

Who sees a money column:

- **Roles set:** only a user with one of those roles (and who may open the grid: read on BOM and Item). The role decides,
  not read permission on Item Price or Bin, so a Price List column's prices are read with `frappe.get_all` (User
  Permissions do not cut them). A user with read permission on Item Price but none of the roles does not see it. Saving
  the settings refuses a line that is not a Role.
- **No Roles:** a user who may read what it shows: a Price List column needs read permission on **Item Price**, and the
  prices are read with `frappe.get_list`, so User Permissions (on the Price List, the Item) cut them too; a Valuation Rate
  column needs read permission on **Bin**.

The server decides it: a column the user may not see is not in `get_columns`, is never read, and the rows carry no value
for it. Example: Cost with Roles *Purchase Manager* and *Stock Manager*, Dealer and Retail with Roles set to every role
that opens the page, so a user with no read on Item Price still sees them. A company sets the rows in its own setup (SpiritAI sets Cost,
Dealer and Retail); a row's column id is `price_<row name>`, which the settings row keeps when rows are added or removed.

**Filters under the column headings.** A box under the heading of **Item**, **Item Name** and each **text field of BOM
Item** that has a column (Data, Select, Small Text, Text, Long Text and Read Only fields, such as a company's Dyaco No.:
no name of a company's field is in this app) filters the grid. The server does it (the call sends `filters.columns`,
`{column: text}`, a moment after the last key): a row stays when its value has the text in it, whatever the case, and a row
must pass every box. Item and Item Name filter the plain list of Items too; a BOM Item field has a value only on the lines
of a BOM, so with text under it and no BOM chosen the grid says to choose a BOM. With a BOM, the matching lines come with
the lines above them, as with Item Group. A name in `filters.columns` that is not one of those columns is ignored.

**Rows under a row.** A row that can open sends no rows below it; `get_children(node, filters)` returns the rows under a node: a machine's default BOM lines,
or a line's sub-BOM lines, then the part's alternatives. A node the user opens shows everything under it: Item Group
and the text under the column headings choose the top rows only. When a BOM is chosen with one of those filters,
the page sends every level, so a part deep in a sub-BOM is found with the lines above it. Each row has a stable `key` (`item:<item>`,
`bom:<BOM>/line:<BOM Item>`, `alt:<parent key>/<item>`), a `kind` (`machine`, `item`, `line`, `alternative`,
`placeholder`), an `indent` and a `parent_key`.

**Paged rows.** `get_page(filters, start, page_length, sort_by, sort_order)` is the call of a grid that loads more
rows as the user scrolls, and keeps what it has loaded. It answers `{rows, total, next_start, expanded, header, changes, max_page_length}`
(`header` and `changes` are for a compare, see "Compare two BOMs"):

- **No BOM, nothing else chosen:** every Item the user may read (Show disabled applies), a generic item search. The Item
  Group and the text under Item and Item Name narrow it. Text under the heading of a BOM Item field needs a BOM, so with
  one and no BOM the page is empty. The Items
  are read with `frappe.get_list`, so User Permissions and the Item's role permissions cut both the rows and `total`.
  An Item with a default BOM is a *machine*.
- **A BOM chosen:** the BOM's own lines. With an Item Group or text under a column heading, each top line comes with
  the matching lines under it (`expanded` is true); `total` and `next_start` count top lines. A row
  with matching lines under it in such a page has its sub-BOM open, so it opens only to the alternatives of its part:
  its `has_children` is true only for a part with alternatives, and `alternatives_only` is true. Send that to
  `get_children`. A row with no lines under it in the page opens as in any other page.
- `start` is where the page begins, `total` is how many top rows match in all pages, and `next_start` is where the next
  page begins (None on the last page: the client has no "load more" to ask).
- `page_length` is the user's page size. It is cut to the site's limit, and `max_page_length` says what that is. No
  `page_length` asks for the limit.
- Every row has `has_children`: true for a machine, a line with a sub-BOM, and a part with alternatives, so the client
  shows an arrow with no "Loading..." row. `get_children(node, filters, alternatives_only)` returns the rows under such a
  row (it still sends "Loading..." rows under rows that can open). With `alternatives_only` (the row says so) it returns
  the alternatives only, because the part's sub-BOM is open in the page already.

`get_page` also answers `stock_warehouse`: the warehouse the stock columns count in, blank for every warehouse.
`get_columns()` answers the grid's columns (`filterable` marks the ones with a box under the heading; `currency` is a money column's currency), with the Change column of a compare first; the grid shows Change only in a
compare.

Stock (Stock, Reserved, Backorder, Available, On Order, and each part's alternatives in stock), Attachments, the money columns and the default BOM are worked out for
the rows of the page only, with one query of each kind. That is why **the server sorts only by a column of the Item
itself**: Item (`item_code`), Item Name (`item_name`), Item Group (`item_group`), Brand (`brand`) and UOM
(`stock_uom`). Sorting by a stock column or a count would mean working it out for every Item first, which is what
paging avoids. `sort_by` is checked against that list, never put in the query as text; any other column is refused
(`sort_order` is `asc` or `desc`). A client sorts those other columns only among the rows it has loaded, or turns their
sort off. With no `sort_by` the Items come by code and the lines of a BOM in the BOM's own order; with a BOM, `sort_by`
sorts the top lines on the server too.

**Item Explorer Settings** (a Single, System Manager): **Max rows per call**, default 2000. No call sends more rows than
that. There is no fixed row cap in the code. Each user's own page size is a user setting that the page stores; it can not go
above this limit. The table **Money columns** adds columns (see "Money columns").

**Access.** Each call needs read permission on BOM and Item, and on the chosen BOM; the page is for the roles in its
record (Stock, Purchase and Manufacturing users and managers, and System Manager).

**Checking it on a site.** `item_explorer/__tests__/test_live.py` makes Items, stock, a part-delivered Sales Order, Purchase
Orders, BOMs, an amended BOM and three versions of one BOM to compare, on a real ERPNext site and checks the numbers worked out by hand. It is skipped where Frappe is
not installed. On a test site (`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`, then
`bench --site erp run-tests --module hub_erp.item_explorer.__tests__.test_live`.

## Exploded View

A parts drawing of a machine, with a hotspot at each numbered callout. The viewer (see "The viewer" below) lets a person
click a callout and see the parts it names. The record, the join, the importer, the Desk viewer, the hotspot editor and the
shop's drawing page (see "Parts diagrams in the shop" below) are here. The module is **Hub ERP**.

**Exploded View.** Named by its `title` (unique, for example `GT85-YT101`).

| Field | Holds |
| --- | --- |
| `item` | The machine (an Item) |
| `bom` | The BOM whose lines the callouts name. Empty: the Item's default BOM (ERPNext's `get_default_bom`). It must be a BOM of `item` and not cancelled |
| `show_in_shop` | **Show in shop**, off by default: the shop shows the drawing to every visitor (see "Parts diagrams in the shop"). Tick it once the hotspots are checked |
| `drawing` | The source PDF (Attach) |
| `drawing_svg`, `drawing_png` | The drawing for the web and the motion picture, made by the import (read only; see "Import from PDF") |
| `import_status`, `import_report` | The state and the report of the last import (read only) |
| `page_width`, `page_height` | The PDF page in points (72 to the inch). Every hotspot number is in the space of this page; hotspots need both |
| `turn` | Which way up the drawing is: the degrees (0, 90, 180 or 270) to turn the page clockwise to read it upright. Empty: `import_turn`. A person chooses it to correct the import, or for a drawing with no BOM numbers to find the way up by; the import reads the page at it and keeps it |
| `import_turn` | The turn the last import found (read only; see "Sideways drawings" below) |
| `hotspots` | Table of **Exploded View Hotspot** |

**Exploded View Hotspot.** `callout_number` (Data: the number printed at the callout), `x`, `y`, `w`, `h` (the box in
points from the page's top left; `w` and `h` above 0), and `anchors` (JSON: where the leader line ends). Many hotspots may
share a number; the drawing's 95 can be drawn 18 times. The import also fills `source` (where the callout came from),
`ocr_text` (what OCR read) and `checked` (a person has looked at it).

**The callout field.** Hub Core does not know which BOM Item field holds the number. **Exploded View Settings** has
"BOM Item field that holds the callout number": a list of the BOM Item fields that hold text or a whole number (Data,
Int, Small Text, Select), so a company's own custom field is among them. A company sets it in its own setup, for
example to `dyaco_no`. Empty by default, and then no hotspot gets a line. Saving a field that is not in the list is
refused.

**Import from PDF.** A button on the form, when the Drawing (PDF) is attached and saved. It runs
`hub_erp.exploded_view.job.import_from_pdf` as a background job (queue `long`, 30 minutes), as the user who pressed it.
The job reads page 1 of the PDF and writes, on the record:

| What | How |
| --- | --- |
| `drawing_svg` | The page's drawn lines and shapes as one compact SVG, in the PDF's points (1 unit to 1 point, origin at the top left, the space of the hotspots). Paths of one look are joined, so the GT85 drawing's 54,864 paths are 5 elements and 3.9 MB. Text and pictures on the page are left out; the report counts them. A page with no drawn lines (a scan) has its picture in the SVG instead, and so does a page with too many lines for one file (see "What is not read") |
| `drawing_png` | A grey picture of the page, 3600 pixels on its long side (about 640 KB), for a viewer to show while its camera moves |
| `page_width`, `page_height` | The page in points |
| `hotspots` | One row for each callout: the box, `anchors` (the leader line ends), the suggested number, `source`, `ocr_text`, and `checked` off |
| `import_report` | The counts, and what to look at (below) |

The SVG and the PNG are private files of the record. The shop's drawing page serves the PNG and the SVG of a drawing it shows
through its own call (`shop.drawing_file`). It never sends the PDF.

The import reads the PDF only when the user can read every File row with its URL. Frappe gives the same private URL to
the same bytes uploaded twice, so a PDF that is also attached to a record the user cannot read is refused: the status
is Failed, and the report says: "This PDF is also attached to a record you cannot read. Ask an administrator to give
you read access, or to run the import." The same goes for a private file with no record that the user cannot read: on
save, Frappe would attach that file to the view, so the view hides the link from Frappe's attach hook, and the file
is left as it was.

The import also reads the BOM, to match the callouts. A user who cannot read that BOM gets the status Failed, and the
report says: "You cannot read BOM <BOM>, so the callouts cannot be matched to it. Ask an administrator to give you read
access to BOMs, or to run the import."

*Finding the callouts.* The vector data comes first, and OCR only reads what the vector data cannot say:

1. If the page has a **text layer**, a run of characters that is a callout number (read in the PDF's own order, across
   or down the page) is a callout with exact text. A number drawn twice in one place (a bold) is one callout, and a
   page-picture read (step 3) that is no bigger than a callout and at least half inside it is not taken.
2. Otherwise each small black filled shape of the commonest height is a callout (a drawing program stores digits as
   shapes). The shape's **box is exact**. Shapes side by side on one line are one callout. Its digits are read by
   **tesseract** as a suggestion: the shape is drawn alone, black on white at 360 dpi, so the part lines that touch the
   number are not in the picture. Callouts with the same outline name the same number, so each outline is read once.
3. **The page as a picture.** The whole page is drawn grey at 300 dpi and tesseract finds the numbers on it (sparse
   text, digits only, and the letters that end a BOM number: see "The number" below), each with its box. A drawing
   whose numbers are drawn with lines (a CAD line font: about 300 of Spirit's 700 drawings) has no shapes for step 2,
   and an image-only PDF (a scan) has no drawn lines at all; this read is how their callouts are found. The page is read
   again at 200 and 400 dpi, as each read finds about two thirds of the numbers and not the same two thirds, and again
   at 200, 250 and 500 dpi with its lines made 0.3 points thinner on each side: a line font draws its digits as thick as
   the part lines, and tesseract misses many of them until they are thinner (on four of Spirit's sideways drawings the
   import names 464 BOM numbers without these reads, 665 with them). Where the reads disagree the number most of them
   read is taken, but a read that is part of a longer BOM number read there at a confidence of 70 or more has no vote:
   OCR often reads only the "63" of a 163 drawn with lines, and 63 is on the BOM too. A read with a digit-sized piece of
   ink right beside it on its line, and no part line going past, is read again on the thin pictures, widened to take the
   ink in; the longer read is taken when it is a BOM number that starts or ends with the first ("76" of 176). Two reads
   of one number whose boxes touch, and a read inside a longer one that holds its digits, are one callout. A BOM number
   is taken at an OCR confidence of 30 or more, any other number only at 80 or more, and a lone digit that only one read
   finds only at 80 or more (OCR reads a bolt head as a "4"); when the drawing's leaders are found, a lone digit that
   only the picture found and no leader starts at is not taken either. These callouts are taken
   when they name more of the BOM's numbers than steps 1 and 2 do (always on a scan), beside the ones those steps found.
   An outline callout that OCR left unread, or read as a number the BOM does not have, takes the BOM number the page
   picture has in the same place. Digits set far apart (each its own shape group) that the picture reads as one BOM
   number are joined into one callout. And when fewer than 30 % of the picture's BOM numbers (leaving out those at a
   step 1 callout) sit on a small black shape of their size, the shapes are not the callouts (bolt heads, or pieces of
   numbers drawn with lines): only the shapes whose own read is the number the picture reads on them are kept, and the
   report counts the others.
4. **Sideways drawings.** Many A4 drawings are drawn on their side: every number reads from bottom to top, or top to
   bottom. The page picture is read as it is and turned a quarter each way, and the turn whose read names the most BOM
   numbers is the drawing's way up: it must name at least 5 more than the page as it is, and 1.5 times as many, so a
   drawing the right way up is not turned. Steps 1 to 3 then read the page turned upright, and the boxes and leader ends
   are turned back. The hotspots are always in the page's own space; the viewer turns the page upright by the same turn
   (see "The drawing" below). The import writes the turn it found to `import_turn`, and the report says the drawing was
   turned. When the form's `turn` is chosen, the page is read at that turn (180, upside down, too) and there is no vote.
5. A page with nothing on it (no drawn lines and no picture) is not supported. An image-only PDF needs tesseract: without
   it the import fails, and the report says "Not supported here: image-only PDF".

*Leader lines.* A leader's end is the far end of a line that starts at the callout's box. A drawing usually draws leaders
thinner than part lines, so the stroke width whose lines most often start at a callout is taken as the leaders'. When
none stands out (the leaders are as thick as the part lines), the width that reaches most callouts is taken, and only
lines up to 60 points long count.

*What is not read.* A drawing may draw past the page's edge, where nobody sees it. A callout with less than half its box
on the page is left out, and one with more is cut to the page, so a row never starts left of or above the page (an X or
Y below 0 is refused when the row is saved). A filled shape with no area and no visible outline (a hairline some drawing
programs write as a fill, by the hundred thousand) is not read: it is no digit, and an SVG does not draw it. When the
page's lines would still make an SVG larger than the limit `save_file` allows (10 MB, or the site's `max_file_size`), as
with a scan traced to one tiny square for each pixel, `drawing_svg` is one picture of the page at the same size and the
report says so.

*The number.* A tilde is a dash (`11~3` is `11-3`, as the BOM writes it). When the BOM writes a part's numbers with a
letter after the digits (`51L` and `51R`, its left and right), a callout may end in such a letter, and OCR may read it;
on a drawing whose BOM has no such number, a callout is digits only, so a note such as `4X` is not one. When the BOM
has callout numbers, a read that is not one of them is read again: without the digit limit (a note such as
`15 -(106PCS)` is text, and `78(6PCS)` is 78), then as a slip put right to the one BOM number it can mean (`719` for
79, or `1~21` for 11-21: OCR drops the first 1 of 11; the dash of a range is never taken out, so `1~21` is not 121),
then at other sizes. The raw read stays in `ocr_text`. OCR is a suggestion: it misreads some
numbers (the "1" of the TK700 drawing as "4", "77" as "7"), and a misread that is another BOM number is not seen by any
check. The report lists the BOM numbers that no callout has, which is where such a misread hides.

*Matching.* The numbers are matched to the BOM lines the way `get_view` does (the BOM Item field of Exploded View
Settings, the view's BOM or its Item's default BOM). The report says how many callouts matched, lists the numbers
that are not on the BOM (with how many callouts each), and the BOM numbers with no callout. In the hotspot table a
callout with no BOM line is red.

*Checking.* Every imported hotspot is a suggestion with `checked` off. A person looks at the table (and later at the
editor), fixes what is wrong and ticks `checked`, or uses "Hotspots > Mark all as checked". Import again later and the
checked hotspots stay as they are; the others are replaced, except that a new callout on top of a checked one is not
added. The files are replaced.

*Without tesseract* the import still places every box it finds in the vector data, with the number `?`, and the report
says so. It does not read the page picture, so it finds no way up: only a `turn` chosen on the form turns the page.

*Libraries and licences.* Permissive only; nothing AGPL (not PyMuPDF or mutool). **pypdfium2** (BSD-3 and Apache-2.0,
with PDFium) reads the vector data and draws the PNG, and **Pillow** (MIT-CMU) draws the digits for OCR. Both come with
ERPNext (pdfplumber needs pypdfium2) and Frappe, so the app lists neither. **tesseract** (Apache-2.0) is a program, not a
Python package, and about 30 MB: the company ERPNext image installs it with apt (`tesseract-ocr`,
`tesseract-ocr-eng`; the kit's `image/Dockerfile` does, as root, then back to `frappe`), and so does the test-site
tool's `site.Dockerfile`. A company whose own Dockerfile builds the image must add the same step.

**PDFs with a path in front of the header.** Dyaco's drawing PDFs begin with the network path they were saved from, then
`%PDF-1.6`. Readers accept that, but Frappe's upload check for JavaScript in a PDF (pypdf) does not: it failed with
"Cannot find Root object in pdf" on both drawings tried, so they could not be attached at all. `exploded_view/pdf_file.py`
is mixed into File (`extend_doctype_class` in `hooks.py`, as the S3 app does) and runs the same check on the bytes from the
header on. The file is saved as it was uploaded, and a PDF with nothing in front is checked as before.

**Checking it on a site.** `exploded_view/__tests__/test_live_import.py` runs the import on a small PDF written by hand
(with OCR faked), and the rest of `exploded_view/__tests__` checks the reader, the callouts and the SVG against that
PDF's own numbers, with no site. The real drawings used while building it are not in the repository.

**`hub_erp.exploded_view.api.get_view(name)`** (whitelisted, for signed-in staff, not for guests). It returns the
view's fields, `turn` (the form's `turn`, else `import_turn`, else 0), `bom` (the one used), `callout_field`, and `hotspots` in order. Each hotspot has its box, its `anchors`
as data, and `lines`: the lines of the BOM whose callout field matches the hotspot's number (`rule.match_key`: text with
spaces trimmed, a tilde as a dash, and no leading zero in a run of digits, so the BOM's `43~01` matches the drawing's `43-1`
while `51L`, `51R` and `51` stay apart), in the BOM's order. The match only compares: the BOM and the hotspot keep the number
as they write it. One number may have several lines, and a callout that names no line has an empty `lines`.
A line has `name`, `idx`, `item_code`, `item_name`, `qty`, `uom`, `stock_qty` (the quantity in the part's stock UOM), `stock_uom` and `bom_no`. The caller needs the right to read
the view and its BOM.

**`get_view` also gives `callouts`**: every callout number of the BOM with its lines (`{"7": [{item_code, ...}]}`), also the
numbers no hotspot has. The editor uses it to tell a number the BOM has from one it lacks, and to list the BOM numbers with no callout.

**Rights.** System Manager, Item Manager and Manufacturing Manager create, change and delete. Stock Manager, Stock
User, Manufacturing User, Sales User and Purchase User read. Track Changes is on. The only guest calls are the shop's
(`exploded_view/shop.py`), and they answer only drawings with "Show in shop".

**Item form.** The Item's "Connections" lists its Drawings (`override_doctype_dashboards` in `hooks.py`), with a count
and a New button that fills the Item.

### The hotspot editor

The **Exploded View** form has a section **Edit on the Drawing**, shown once the record is saved and has a drawing and a page size
(the import sets the size). It is the viewer of the next section with an editor on it: the same camera, search and theme
variables. It changes the rows of the form's Hotspots table, so the record is saved like any record (the Save button of the
editor, Ctrl+S, or the form's Save); nothing is written before that.

| To | Do |
| --- | --- |
| Select a callout | Click its box. A search hit, the "Next unchecked" button and the number chips fly the camera to it; a click on a box does not move the camera |
| Move it | Drag the box. The arrow keys move it 1 point, 10 with Shift |
| Resize it | Drag one of the eight handles of the selected box. The opposite edge stays; a box stops at 2 points and at the page edge |
| Add one | "Add callout" (or `a`), then click the drawing, or drag a box. A click makes a box of the median size of the boxes there are. A chip in "BOM numbers with no callout" does the same with that number already set |
| Set the number | Type it in "Callout number" and press Enter. A tilde is a dash (`11~3` is `11-3`) and spaces round it go, as in the import |
| Delete it | The Delete or Backspace key, or "Delete callout" |
| Undo, redo | The tool buttons, Ctrl+Z, Ctrl+Shift+Z or Ctrl+Y (200 steps; saving forgets them) |

A box you add, move, resize or renumber is marked **Checked**, so an import again keeps it. An added box has source "Editor" and no leader end (the editor does not draw leader ends: the callout is placed
by its box). Colours on the drawing: a dashed box is not checked yet, red is a number no BOM line has, or no number at all. A callout with no number
cannot be saved (the field is required). The side panel with nothing selected counts the callouts, the unchecked ones, the numbers not on the BOM, and
lists the BOM numbers that no callout has.

**Look.** The editor adds no look of its own. Its buttons are Desk's (`btn btn-default btn-sm`, `btn-primary` for Save and for the Add tool
while it is on, `btn-danger` for Delete callout), its inputs are `form-control input-sm`, and the corners are Frappe 16's `--radius-lg` (pane and
side panel), `--radius` and `--radius-sm`. In the form the pane takes the shape of the page (`--ev-aspect`, the page's width over its
height, which the viewer sets), so the whole drawing fills it from the top on open, up to the height of the window.

**The code** is in `public/js/exploded_view/`. The geometry is `boxes.js` (move, resize, draw, the handle under a point; every box stays on
the page, with hundredths of a point), the callouts and their undo are `store.js`, how a number meets the BOM is `callouts.js`, and how the
editor's callouts become the form's rows is `rows.js` (`planRows` says which rows to add, change and remove). They have no DOM and are tested with
numbers worked out by hand (`__tests__/`). `editor.js` is the DOM part. The viewer is given the editor as `edit`; it hands it the pointer gestures on the
drawing and the keys, and shows the editor's side panel and tool buttons. `exploded_view.js` of the doctype joins it to the form (`apply_spots`).
To mount it elsewhere: `hub_erp.exploded_view.createEditor({spots, callouts, onChange, save})` and `mount(host, {view, edit})`, with
`hub_erp.exploded_view.rows.{spotsFromRows, viewRows, planRows}`.

**Not in the editor:** leader ends (the `anchors`) are kept as the import made them, never edited.

### The viewer

The Desk page **Exploded View** (`/app/exploded-view-viewer/<Exploded View>`, and `?callout=<number>` to fly to a callout)
shows the drawing with a box at every callout. A click on a box, a search hit, or the ‹ › buttons (for a number drawn in
several places) flies the camera to the callout and fills the side panel with the BOM lines that carry the number:
name, part code (a link to the Item), quantity in the machine, and ERPNext's price and stock. It is for the roles that
may read an Exploded View. Where it opens from:

- the **Exploded View** form: the "Open in the viewer" button (once the record has a drawing);
- the **Item** form: "See it on the drawing", when a drawing's BOM has the Item with a callout number that the drawing
  has a hotspot for. It opens the viewer at that callout, and is a list when the part is on more than one drawing;
- the **BOM** form: "Open the drawing", for the drawing whose BOM it is.

**Camera.** `{centre, scale}` in PDF points. `flyTo` is the one transition for every move: it starts from where the camera
is now (even mid-flight), follows the smooth zoom path of van Wijk and Nuij (the one d3-zoom uses, so position and scale
move together and a long trip pulls back a little), eases in and out with no overshoot, and takes 480 to 950 ms by
distance. A new move cancels the one running. Zoom out stops at the whole drawing, zoom in at 10 pixels per point (or 12
times the overview if that is more), and the centre stops 40 pixels past the paper edge. With "reduce motion" on, a move is
one step. Drag pans, the wheel and a pinch zoom, a double click zooms in; Esc is the whole drawing, `+` `-` zoom and `/` is
search (keys work while the viewer has focus).

**Search** matches the callout number, the part code and the part name of the first BOM line; the exact callout comes first,
then the exact code, then callouts and codes that start with the text. `11~3` is read as `11-3`, as the drawing writes it.

**Price and stock** come from ERPNext when a callout is picked, never from the drawing: the price is the Item Price of the
Selling Settings price list that holds today (a quantity break, a price in another UOM, and a price for one customer, supplier or batch are not used), and the stock is the Bin
quantity in the Buying Settings stock warehouse (every warehouse when none is set), less what customer orders have
reserved. No price shows "No price", never a made-up one. `get_part_info(item_codes)` gives both, `drawings_for_part(item_code)`
and `drawings_for_bom(bom)` find the drawings for the buttons above.

**The drawing.** The viewer draws the source PDF in the browser with pdf.js (Apache-2.0, `pdfjs-dist`). Everything that knows the
drawing is a PDF is in `public/js/exploded_view/drawing.js`. It draws the page upright, turned by the view's `turn`; the
hotspots stay in the page's own space, and `public/js/exploded_view/turn.js` maps points, moves and boxes between the two
(pointer drags and the editor's arrow keys move a box as it shows on the screen). `openDrawing(view)` returns the page size, the turned size (`shown`), a picture of the
whole page (`motion`, drawn once at 3 pixels per point, which the browser only scales while the camera moves) and
`sharpen(region, pixelsPerPoint)` (the part on the stage drawn at its size, laid over the motion picture 250 ms after the camera
stops, only when the camera is closer than the motion picture reaches). The page is read from the file on the record (`drawing`),
by the user's own session, so a private file works. A view with no `drawing` but a `drawing_png` (the shop's) is drawn from the
importer's pictures instead: the PNG is the motion picture, and the sharp picture is cut from the SVG (`drawing_svg`, in the
page's points), or from the PNG when there is no SVG. Both pictures are of the page as it is, so they are drawn turned by the
view's `turn`, as the PDF is.

**Mounting it elsewhere.** `frappe.require(["exploded_view.bundle.js", "exploded_view.bundle.css"])`, then
`hub_erp.exploded_view.mount(element, {view, partInfo, callout, itemUrl, translate, locale, edit})`, where `view` is the answer of
`get_view`, `partInfo(itemCodes)` a promise of `get_part_info`'s answer, and `edit` the hotspot editor (see above). It returns `select(callout)`, `reset()`, `setHotspots(rows, keep)`, `camera()`,
`refreshActions()`, `whenReady` and `destroy()`. The option `onSelect(callout|null)` says when the selection changes. The shop's
page also gives `lineView(line)` (its own block for each BOM line: `{node, show(info)}`), `openLabel` (the label of the button to the
first part's page; with no `itemUrl` address there is no button) and `source` (the panel's last line when nothing is picked). The option `lineAction` (`{label, doneLabel, isDone(line), run(line)}`) puts a button under each BOM line of the panel; the Item Explorer's Drawing pane uses it for "Add to Picked", and `refreshActions()` repaints the buttons after what `isDone` reads has changed. The buttons are Desk's own (`btn btn-default`, `btn btn-primary`)
and the stock is Desk's `indicator-pill` (`In stock: <qty>`, `Out of stock`). The rest of the style takes every colour, radius
and shadow from the site's theme variables (`--primary`, `--fg-color`, `--border-color`, `--text-muted`, and Frappe 16's
`--radius-sm`, `--radius`, `--radius-lg`), so a theme restyles it.

**Speed** (the GT85-YT101 drawing: one A3 page, 54,867 paths, 342 callouts; headless Chrome, no GPU, on a busy build machine): a
move takes 59 to 66 frames over 1.1 s, a median frame of 16.7 ms and a worst frame of 17 to 67 ms (one slow frame, on the first move);
drawing the sharp picture at 10x takes about 190 ms and costs no frame above 34 ms. Opening the drawing is the slow part:
pdf.js draws the whole page once, which took 4 to 8 s with the page frozen in half-second steps, behind a "Drawing the page…" note.
The importer's ready-made PNG or SVG (`drawing.js`) is meant to remove that wait.

**Known limits.** The red stamp's Chinese text on the GT85-YT101 drawing is not drawn: pdf.js needs its character maps for it
(`cMapUrl`), which the bundle does not carry. The highlight is the callout and its leader end, not the part's outline (the PDF has no
part shapes).

### Parts diagrams in the shop (`exploded_view/shop.py`)

A customer opens a finished good's drawing in the shop, picks a number and buys the part. Every visitor sees it, guests too.

**Which drawings show.** A drawing shows only when both say yes:

- **Show in shop** is ticked on the Exploded View. Staff tick it once the hotspots are checked. It is off by default.
- Its finished good (`item`) is one the shop's **finished good filter** lists: Shop Finished Good Filter Settings (see "Finished good filter"). That is a default, active, submitted BOM and the filter's
  conditions. So the filter decides which finished goods may have a drawing in the shop, and the box decides which drawings are ready.
  A drawing of a finished good the filter leaves out never shows, even when ticked. With no finished good filter, no drawing shows.

The site must also name the callout field (Exploded View Settings), and the drawing must be imported (it needs its motion PNG). There is no second set of settings.

**Where customers find it.**

| Where | What |
| --- | --- |
| Above the product list, with finished goods picked in the finished good filter | A card for each picked finished good that has a drawing: the drawing's picture, "Parts diagram", the finished good's name and "Open the drawing". One finished good is one card. Two or more are a carousel, one card at a time: swipe on a phone, or the ‹ › buttons and the dots. The first time in a visit the row becomes a carousel (a second finished good with a drawing is picked), it scrolls half a card to the left, stops a moment and comes back, once, in 1.2 s. Not with "reduce motion" on. A finished good with no drawing has no card |
| A part's page, "Fits N finished goods" | "See it on the drawing (37)" beside each finished good whose drawing shows the part. It opens the drawing at the part's first callout |

**The page** is `/parts-diagram/<finished_good>` (`www/parts_diagram.py` and `.html`, `website_route_rules` in `hooks.py`). Add
`?drawing=<Exploded View>` for one of several drawings of a finished good: the page then lists them all, and with no `drawing` it opens
the first by title. `#<callout>` flies to a callout, and every pick writes it. So back, a shared link and guest checkout's reload
come back to the same part. A finished good with no drawing in the shop is "not found". The breadcrumb is Home › All Products ›
the finished good (the list with the finished good ticked), and "All parts for this finished good" goes there too.

The page is the viewer (`parts_diagram.bundle.js`, `public/js/exploded_view/shop_page.js`) with a buy panel in place of the Desk
one. On a phone the drawing fills the screen. A picked number opens the panel as a bottom sheet under the drawing, and the
drawing gets shorter and keeps the callout in view. "Whole drawing" closes the sheet.

**The buy panel** follows Webshop's own rules (`public/js/exploded_view/shop_panel.js`), so it never sells what the part's page would not:

| Case | The panel shows |
| --- | --- |
| In stock, priced | The price, "In stock" (with the count when Webshop shows counts), a quantity and **Add to cart** |
| Out of stock | "Out of stock", and the button is off. With "Allow items not in stock" in Webshop Settings, Add to cart shows |
| On backorder | "Available on backorder". Add to cart only with "Allow items not in stock" |
| No price | "Price on request" and "Ask us about this part" (`/contact`). No Add to cart |
| Price hidden for guests | "–" for the price, and a "Sign in to see the price" button to the sign-in page and back |
| Not sold online (no published Website Item) | "Not sold online" and "Ask us about this part". The name and code still show |
| One callout, many parts | One block for each BOM line, each with its own price, stock and button |

The price and stock are Webshop's own `get_product_info_for_website`, so the shop's price list, Pricing Rules, "Hide Price for
Guest" and the website warehouse apply. Add to cart is Webshop's own `update_cart`. It sets the part's quantity in the cart,
so the panel asks for what is in the cart plus the quantity picked, and shows "In your cart: N". A guest's first Add to cart
starts guest checkout and reloads the page (see "Guest checkout"). The address keeps the callout, so the drawing comes back at it
and the part is added. A signed-in customer adds in place: "Added to your cart · View cart".

**Guest calls** (`allow_guest`). They read with no permission test, and they answer only drawings that show:

| Call | Answers |
| --- | --- |
| `shop_drawings(finished_goods)` | The cards: for each picked finished good (at most 100) with a drawing, its name, the first drawing's title, picture, `turn` (the card turns the picture upright, as the page does) and page address |
| `shop_drawings_for_part(item_code)` | The part-page links: `{finished_good: {title, callouts, url}}`. Nothing for a part that is not published |
| `part_offers(item_codes)` | The panel: Webshop's price and stock for at most 20 published parts, and the Webshop Settings the panel follows |
| `drawing_file(view, kind)` | The motion PNG (`kind` "png") or the SVG ("svg") of a drawing that shows. The SVG is sent as a file to download, so opening its address shows no page. Only the File attached to that Exploded View with that address is sent, so a private file of another record never is. The source PDF is never sent |

The page itself carries the view (`shop_view`): the drawing's size and `turn`, the callouts that name a part, and for each BOM line only
`item_code`, `item_name`, `qty`, `uom` and `route` (its shop page), and the PNG's and SVG's `drawing_file` addresses. The BOM's
name, the private file addresses and the PDF are not in it: `drawing` is blank, and the viewer draws the pictures.

**Known limits.** The page downloads the PNG and the SVG on every visit (no cache header), and the card's picture is the import's
3600-pixel PNG, shown small. A finished good with several drawings has one card, for its first drawing by title.

## Purchasing settings

The first part of the supplier and purchase order work: fields and settings. The usage job reads some of
them (see "Usage"), the ordering job reads the order cycle (see "Ordering"), and the Supplier PI check reads
the price tolerance (see "Supplier PI"). The fields that "Send to supplier" reads are in "Purchasing". No
ERPNext field is hidden or changed. `hooks.py` runs `purchasing.apply.apply_purchasing` as `after_install` and `after_migrate`,
on a site with ERPNext, and site setup runs it again after the setup wizard (see "Site setup"). A second
run changes nothing a user set.

- **Order cycle on Supplier Group.** `order_every_weeks` (empty or 0: no cycle), `order_weekday`,
  `order_start_date`, and the read-only `last_order_date` and `next_order_date`. A user makes the groups
  and sets each group's cycle; nothing here names a supplier or a group. On save, `next_order_date` is
  the first order day after `last_order_date` (the first one on or after `order_start_date` when there is
  none): the `order_weekday` that is a whole number of `order_every_weeks` weeks from the first
  `order_weekday` on or after `order_start_date`. It is empty while the cycle is not complete. The weekday
  and start date are required when `order_every_weeks` is above 0. The rule is the plain function
  `purchasing.order_cycle.next_order_date`, which the ordering job uses again after it sets `last_order_date`.
- **"Purchasing" section of Buying Settings**, on its first tab, Defaults, after `supplier_group`:

| Field | Default | Is |
| --- | --- | --- |
| `stock_warehouse` | empty | The warehouse, with the ones under it, that stock is counted in. The usage job and the ordering job need it (see "Usage", "Ordering") |
| `usage_days` (label "Usage Window (Days)") | 180 | The rolling window: the last this-many days, today included, of outflow behind an item's daily usage. Above 0 |
| `reorder_mode` (label "Reorder Mode") | Typed by hand | Who sets the Item Reorder level and quantity: "Typed by hand" (the user types them; the usage job writes no row) or "From usage" (the usage job writes them). See "Usage" |
| `cover_days` (label "Order Cover (Days)") | 30 | Days of usage an order covers. Above 0. Used in the "From usage" reorder mode |
| `safety_days` (label "Safety Days") | 0 | Days of usage kept as a buffer, added to the lead time days in the reorder level. Not below 0. Used in the "From usage" reorder mode |
| `usage_stock_entry_types` | one row, "Material Issue" | The Stock Entry Types that count as usage (child DocType `Usage Stock Entry Type`) |
| `add_lead_time_demand` | on | Add the usage during an item's Lead Time Days to its reorder level, as ERPNext's report does. Used in the "From usage" reorder mode |
| `pi_price_tolerance` | 5 (percent) | How far a supplier invoice price may be from the list. Not below 0 |

A default goes in only where nobody decided yet: a number or check with no stored value (a saved 0 stays),
a table with no row. A Stock Entry Type the site lacks waits for the next run (`bench migrate` or site setup).

**Six months of usage.** A company that wants six months of usage sets 183 days for the window, the cover and
the Safety Days, with Add Lead Time Demand off. The level is then the quantity (plus the Item's Safety Stock). The
Item's Safety Stock is added to the level only, so an item with a Safety Stock above 0 has a level above its
quantity. An item with no usage and a Safety Stock above 0 gets level = qty = Safety Stock, so the ordering job can
order it.

- **"Draft Purchase Orders Ready" Notification.** The reminder is Frappe's own Notification, not a setting.
  The first run makes it once: on Supplier Group, event Value Change of `last_order_date` (the ordering job
  sets that date when it has made a group's draft Purchase Orders), the bell ticked ("Send System
  Notification"), the Email channel, and one recipient row, the role "Purchase User". The text links to the
  group's draft Purchase Orders. It is a normal Notification, not a standard one, so users change it in the
  Notification list at any time: the recipients, the CC, the text, the bell or the email, or switch it off.
  The site default `hub_erp_draft_po_notification_made` records the first run, so a Notification a user
  edited, renamed or deleted is never made or changed again. A site that has a Notification of that name
  already keeps it as it is. A site without the "Purchase User" role waits for the next run.
  It needs the site's outgoing Email Account, which the front door email setup (`front_door/email.py`)
  already makes; with none, Frappe's email step fails first and skips both the email and the bell.
  The link filters on Purchase Order's own `supplier_group` field, which the ordering job sets on the
  drafts it makes (see "Ordering").

## Usage

`usage/` works out how fast each part is used, from ERPNext's own stock. It is modelled on Odoo 19's
`product.product.monthly_demand`, but counts in days, as ERPNext's lead time and its report "Itemwise Recommended
Reorder Level" do: it counts the stock that leaves the stock warehouse, and not a move
inside it, scrap, or a return. It runs once a day (`scheduler_events`), and the **Recompute usage** button
on Buying Settings runs the same function in the background (with the settings as saved) and shows a
message when it is done. It runs whether or not the site has stock movements yet: a part with none gets 0.
It needs `stock_warehouse`: while that is empty, the job writes nothing (no usage, no reorder row) and
logs that the setting is not set, and the button refuses with a message to set it first.

For each enabled stock Item that is not past its End of Life, it adds up the **outflows** of the last `usage_days` days (the "Usage Window
(Days)" setting, a rolling window that ends today, today
included, so both ends count as in ERPNext's report) in one grouped query over the Stock Ledger Entry. A row counts when it is not cancelled, has
`actual_qty` below 0, and sits in the `stock_warehouse` or a warehouse under it, and is:

- a Delivery Note, a Sales Invoice that updates stock, or a POS Invoice row; or
- a Stock Entry row whose Stock Entry Type is in `usage_stock_entry_types`. A row whose Stock Entry moves
  the stock to a warehouse inside the stock warehouse is a move between shelves and never counts. So a
  Material Transfer counts only when its type is in the setting and it goes to a warehouse outside.

A Stock Reconciliation, a purchase return and a cancelled row never count. A customer's return is not
taken off the total.

The job writes up to two things, and only on an Item whose values change (its `modified` stays as it was).
The first it always writes. The second depends on the **Reorder Mode** setting (see below):

- **Read-only fields** in the "Usage" section of Item:

| Item field | Is |
| --- | --- |
| `daily_usage` (label "Daily Usage") | the total outflow ÷ `usage_days`: the report's "Avg Daily Outgoing" |
| `usage_from` | the day of the first counted outflow in the window; empty with none |
| `usage_updated_on` | when the job last changed these values |

- **One Item Reorder row** per enabled stock Item that can still be bought (Allow Purchase on; see "Retiring a part"; reorder mode "From usage" only), in ERPNext's own Auto re-order table
  (`reorder_levels`). ERPNext's reorder rule reads it. The row has `warehouse_group` = the stock
  warehouse, `material_request_type` = Purchase, and `warehouse` = the Item's default warehouse for the
  stock warehouse's company (the Item Defaults table), or else Stock Settings' default warehouse. The
  warehouse must be a shelf (not a group, not disabled) inside the stock warehouse; an Item with none gets
  no row. The row's numbers are:

| Row field | Is |
| --- | --- |
| `warehouse_reorder_level` | `daily_usage` × (`lead_time_days`, when `add_lead_time_demand` is on, + `safety_days`) + the Item's `safety_stock` |
| `warehouse_reorder_qty` | `daily_usage` × `cover_days`; the level when that is 0 and the level is above 0 (ERPNext's Item `validate` refuses a level with no quantity) |

With Safety Days 0 and Add Lead Time Demand on, the level is exactly ERPNext's own: the report's average daily
outgoing × lead time + safety stock, which is also what the Item's help text says. Safety Days is the one setting
added: a buffer in days of usage, so it grows with the usage, while the Item's Safety Stock is a fixed quantity.
Min Order Qty is not in the row: the ordering job raises each order to it (see "Ordering"), and the row stays pure
usage. A worked example, today 2026-10-27, 120 units out in the window, lead time 14 days:

| Settings (window / cover / safety, lead time) | Safety Stock | Daily usage | Level | Quantity |
| --- | --- | --- | --- | --- |
| 183 / 183 / 183, lead time off | 0 | 0.6557 | 120 | 120 |
| 183 / 183 / 183, lead time off | 10 | 0.6557 | 130 | 120 |
| 180 / 30 / 0, lead time on (the defaults) | 10 | 0.6667 | 19.33 | 20 |

Every Item Reorder row with Purchase as `material_request_type` and a `warehouse` inside the stock
warehouse belongs to the job. The job keeps one such row per Item, on the Item's shelf: it writes the
shelf, `warehouse_group` and the numbers into the row with the lowest `idx`, in place, deletes the other
such rows, and makes one when there is none. So a change of the Item's shelf, of Stock Settings' default
warehouse, or of the stock warehouse setting moves the row with it, and a duplicated Item gets its own
numbers in its copied row. An Item with no shelf keeps its rows as they are. The job never touches a row of
another request type, or for a warehouse outside the stock warehouse: a person who wants their own numbers
uses one of those. It writes the rows straight to the database, not by saving the Item. A row of 0 and 0
is normal in the first months: ERPNext's reorder skips it, and it fills in as history builds up.

**Reorder Mode** (`reorder_mode`, Buying Settings > Purchasing, next to the window) says who sets the Item
Reorder level and quantity. The usage numbers above are worked out in both modes.

| Mode | The usage job | The Item Reorder rows |
| --- | --- | --- |
| Typed by hand (the default: a new site changes nothing) | writes `daily_usage` only; it does not read, write, move or delete any Item Reorder row | typed by hand in the Item's Auto re-order table, as in plain ERPNext; ERPNext's own reorder and the ordering job read them |
| From usage | writes `daily_usage` and the Item Reorder row as above | the level and quantity above |

Switching the mode deletes nothing. When the mode becomes "Typed by hand", a row the job wrote earlier stays
in the Item's table as an ordinary Item Reorder row, with the numbers of its last run, which no later run
changes. The user edits or deletes it like a row of their own, and ERPNext's reorder and the ordering job
read it as it is. A row of 0 and 0 does nothing. When the mode becomes "From usage" again, the job takes the
first Purchase row inside the stock warehouse of each stock Item as its own again, as above, and removes the
other such rows; so Buying Settings warns on that save, and a row typed by hand that must stay uses another
request type or a warehouse outside the stock warehouse. For the ordering job to see a typed row it needs
request type Purchase and a warehouse inside the stock warehouse.

In the reorder mode "From usage", an Item with Allow Purchase off still gets its usage, but the job deletes
the rows it owns for it, so no reorder rule picks the part. An Item whose End of Life is today or earlier is
left alone in both modes: nothing is written to it, and its rows stay as they are. In the mode "ERPNext
default" the job never touches a row, so a retiring part keeps the rows the user typed; the ordering job
still leaves it out.

The lead time stays ERPNext's own `lead_time_days`, and `safety_stock` is read, not changed. Stock Settings'
`auto_indent` (ERPNext's automatic reorder) is left as the site has it: the job only fills the rows in.

## Ordering

`ordering/` makes the draft Purchase Orders of a Supplier Group, on the group's order day. It extends
ERPNext's own reorder: the Item Reorder rows (typed by hand, or kept by the usage job in the reorder mode "From usage"; see "Usage") are its order points and
quantities, and ERPNext's own Material Request code makes the drafts. It runs once a day (`scheduler_events`)
for every Supplier Group whose `next_order_date` is today or earlier. The **Make drafts now** button on a
saved Supplier Group runs the same function for that group in the background and shows a message when it
is done. A group that fails is rolled back and written to the Error Log, and the other groups still run.

**It refuses to run while Stock Settings' `auto_indent` (Auto Material Request) is on,** because ERPNext's
own reorder would order the same parts from the same rows, and each part would be ordered twice. The button
says so at once; on a day a group is due, the daily job writes the same message to the Error Log and does
nothing. It also needs
Buying Settings' `stock_warehouse`, and says so when it is empty. Turn `auto_indent` off in Stock Settings.

**The parts of a group** are the enabled stock Items whose default supplier (the Item Defaults table, for the
stock warehouse's company) is an enabled supplier whose Supplier Group is that group. Its order point and its
quantity are the `warehouse_reorder_level` and `warehouse_reorder_qty` of the Item's Item Reorder row (the
Purchase row inside the stock warehouse, lowest `idx` first, typed or written by the job: the ordering job reads
the row and does not care which), and its `warehouse` is where the order is for. A part without such a row has no shelf to order for and is left out. So is a retiring part
(Allow Purchase off) and a part whose End of Life is today or earlier: ERPNext refuses either on a Purchase
Order, and one such part in a group would otherwise roll back the whole group's drafts.

**The rule,** per part, with every Bin quantity added up over the stock warehouse and the warehouses under it:

| Quantity | Is |
| --- | --- |
| `available` | `actual_qty` - `reserved_qty` |
| `in_transit` | `ordered_qty` + `indented_qty` + the quantity on draft Purchase Orders that no Material Request line is behind (a draft line that came from a Material Request is already in `indented_qty`) |
| `backorder` | `reserved_qty`: customer orders not yet delivered |
| due | `available` + `in_transit` is below the order point |
| uncovered | `backorder` - (`actual_qty` + `in_transit`), and 0 when that is below 0 |
| quantity | the larger of the row's quantity (typed, or `cover_days` of usage) + `uncovered`, and the order point - (`available` + `in_transit`) (ERPNext's `max(qty, level - projected)`); then raised to the larger of the Item Supplier row's `min_order_qty` and the Item's `min_order_qty`, then up to a whole unit when the Item's stock UOM must be whole |

A backorder is ordered only when stock and what is on the way do not cover it, since it drives `available` +
`in_transit` below 0 and the order point is never below 0. So a backorder of 10 with nothing on hand, 70 on the
way and an order point of 60 orders nothing, and a part with no usage (order point 0, quantity 0) orders its
backorder. A backorder that stock covers adds nothing: 100 on hand, a backorder of 50, an order point of 60 and
a quantity of 60 order 60. A second run on the same day finds the first run's Material Request in `indented_qty` and orders
nothing. A draft or sent Purchase Order line that was typed by hand counts as on the way too.

When the order point is above the quantity (a long lead time and a short cover), the quantity is what it takes to
get back up to the order point, as in ERPNext's own reorder: an order point of 50, a quantity of 20 and 5 in stock
orders 45, not 20.

**Leaving parts out (the hook `hub_erp_order_exclusions`).** A company app can leave parts out of the drafts with a
rule of its own, without a change to Hub Core. It lists functions in its `hooks.py`, as dotted paths:

```python
hub_erp_order_exclusions = ["acme_custom.purchasing.leave_out.parts_to_leave_out"]
```

```python
from hub_erp.ordering.types.order_part import OrderPart


def parts_to_leave_out(parts: list[OrderPart]) -> list[str]:
	"""The item codes not to order in this run."""
```

For each run (one Supplier Group, from the daily job or **Make drafts now**), after the job has worked out which
parts are due and how much, it calls each function **once** with the whole list of due parts (`OrderPart`: item
code, supplier, warehouse, order point, quantity, minimum, whole-unit flag), not once per part. A rule that has to
look at many records can do it in one query for the batch, so it needs no cache. The function returns the item codes to
leave out (any iterable of strings, or nothing); a code that is not in the list is ignored, and the codes of several
functions add up. A part left out is not on the Material Request or the drafts of that run, is logged by the
`hub_erp` logger, and is due again on the next run. If every due part is left out, the run makes nothing and moves the
group's dates on without the "Draft Purchase Orders Ready" reminder. A function that raises stops the run for that group:
the error goes to the Error Log and no draft is made, so a broken rule never lets through a part it should have held
back. With no function listed, nothing is left out. The usage job and the Item Reorder rows are not touched.

**The drafts.** ERPNext's `create_material_request` (the function its own reorder uses) makes one submitted
Material Request of type Purchase for the company, with each line's Required By at today + the Item's
`lead_time_days`. Then each supplier's lines go to a draft Purchase Order. A supplier with an open draft that
was not sent yet (no "Sent to supplier on") gets the lines added to its newest one, through ERPNext's
`make_purchase_order` mapping; a sent draft is never changed. Every other supplier gets a new draft from
ERPNext's `make_purchase_orders_by_supplier`. Every draft that got lines has its `supplier_group` set to the
group of the run, since the "Draft Purchase Orders Ready" Notification links to the group's drafts by that field.

**A part the open draft already holds** (it was due again before the draft was sent, or **Make drafts now** ran
twice) is not added as a second row, because ERPNext refuses the same item twice in one Purchase Order when
Buying Settings' "Allow Item to be added multiple times in a transaction" is off (its default): "Same item cannot
be entered multiple times." The quantity is added to the row the draft has, in that row's UOM (the stock UOM quantity divided by the row's
conversion factor, up to a whole unit when that UOM cannot be split). The row keeps its warehouse and Required By.
The part is left out of the new Material Request. Where the row was made from a Material Request line, ERPNext
refuses to submit the Purchase Order for more than that line asks ("over limit"), and the Bin's `indented_qty`
would no longer match the draft. So the job raises that line by the same stock quantity: it saves the submitted request
with changed quantities, works out the Bin's `indented_qty`, the request's `per_ordered` and its status again, and
writes a comment on the request ("The ordering job raised the line of ... from ... to ... to match the draft
Purchase Order ..."). A row typed by hand has no line, so no request is touched. Only a row whose warehouse is
inside the stock warehouse grows, because the next run counts no other row as on the way. If the draft holds the
part only in a warehouse outside it, the part is skipped for that run and an Error Log names the part, the draft
and the row's warehouse. Parts the draft does not hold still get new rows, as before.

**After the drafts,** the group's `last_order_date` is set to today and the group is saved, which works out
`next_order_date` again and fires the Notification. A run that ordered nothing sets the two dates without
saving the group, so no reminder says that drafts are ready when none were made.

**Checking it on a site.** `ordering/__tests__/test_live.py` makes a Supplier Group, Items and draft Purchase Orders, runs
`make_group_drafts`, and sets "Allow Item to be added multiple times" off (the test site's setup wizard turns it on, which
hides the duplicate-item error). It is skipped where Frappe is not installed. On a test site: `bench --site erp set-config
allow_tests true`, then `bench --site erp run-tests --module hub_erp.ordering.__tests__.test_live`.

## Retiring a part

A retiring part is one the company still sells but no longer buys. ERPNext has the switch built in: untick
**Allow Purchase** (`is_purchase_item`) on the Item. Hub Core adds no field for it.

**How to retire a part**

1. Receive and bill the open Purchase Orders for the part first (see "Open orders" below).
2. Open the Item and untick **Allow Purchase**. Leave **Allow Sales** on, **Disabled** off, and **End of Life**
   as it is.
3. Save. If a Purchase Order for the part is still open, the form lists it in a warning. The save still goes
   through.

**What each built-in does**

| On the Item | Sales Order | Purchase Order, Supplier Quotation, Purchase Receipt, Purchase Invoice | Usage and ordering jobs |
| --- | --- | --- | --- |
| **Allow Purchase** off | allowed, up to the free stock (below) | refused by ERPNext | the ordering job leaves the part out; the usage job still works out its usage, and, in the reorder mode "From usage", deletes the Item Reorder rows it keeps for it |
| **Disabled** on | refused by ERPNext | refused | both jobs leave the part out |
| **End of Life** today or earlier | refused by ERPNext | refused | both jobs leave the part out |
| **Allow Sales** off | refused by ERPNext | allowed | no change |

Only Allow Purchase off keeps the part for sale. Disabled and End of Life are for a part that is gone for
good: they stop the sale too.

**What Hub Core adds**

- *The ordering job* (see "Ordering") leaves out a part with Allow Purchase off and a part past its End of
  Life. ERPNext's Material Request accepts the first and rejects the second, and its Purchase Order rejects
  both; before this, one such part made the whole Supplier Group's draft run roll back.
- *The usage job* (see "Usage"), in the reorder mode "From usage", deletes the Purchase row it keeps in the Item's Auto re-order table for a part
  with Allow Purchase off, since ERPNext's own automatic reorder does not read the switch. It leaves a part
  past its End of Life alone. A row of another request type, or for a warehouse outside the stock warehouse,
  is not the job's and stays.
- *The Item form* warns when Allow Purchase is turned off for a part that is on a draft Purchase Order, or on a
  submitted one that is still to receive, to bill, or on hold. The warning names the orders (the first 20) and
  does not block the save.
- *The Sales Order* refuses a line for a retiring part whose quantity is more than the free stock in the
  line's own warehouse: the Bin's `actual_qty` - `reserved_qty` (what other Sales Orders have not delivered).
  The message names the part, the rows, the quantity ordered and the quantity available. The lines of one
  part in one warehouse are added up. It is checked when the order is saved and when it is submitted, so a
  part with 10 on hand and 4 reserved takes 6 more, and a seventh is refused. ERPNext's "Update Items" on a
  submitted order is checked too: the order may hold what it already reserves (its undelivered quantity) plus
  the free stock, so a raised line or a new row past that is refused, and a lowered or unchanged line passes.
  A Product Bundle line is no stock item, but the parts ERPNext packs for it (the order's Packed Items) take
  stock like a line of their own. So a retiring part packed in a bundle is checked the same way, with the
  bundle's quantity times the part's quantity in it, and together with the order's other lines of the part,
  direct or in another bundle. The message then says that some of the rows are Product Bundles that pack the
  part, and the row is the bundle's. The parts of other orders' Product Bundles are counted in what they
  reserve. All of it holds on save and submit and on Update Items alike.
  Not checked: an order for a part that is not a stock item, a line with no warehouse, a line or bundle line a
  supplier delivers, and a bundle part with no warehouse.

**Open orders.** ERPNext's Allow Purchase check also stops the Purchase Receipt and the Purchase Invoice of a
Purchase Order placed before, and the submit of a draft, because the part is no longer a purchase item. So
retire a part only after its open orders are received and billed. If the part is on one by mistake, turn Allow
Purchase on again, finish the order, and retire the part again.

**When it was retired.** The Item keeps a Version history (Item has Track Changes on). The Version that changes
Allow Purchase from 1 to 0 shows who unticked it and when. It is in the Item's timeline, and in the Version list.

## Agent access

An AI agent may open drafts, so a person has the final say. It is its own ERPNext user, never a person's:
`hub-agent@erp.invalid`, with the one role `Hub Agent` and no desk access. `apply_agent_access` makes them on
every install and migrate of a site with ERPNext, and a second run changes nothing. Each run sets the user's
one role and its enabled flag again, and the role's rights on the DocTypes below. A DocType the site does not
have yet is skipped, and the next migrate
gives the role its rights on it.

**What the role may do.** It never gets Submit, Cancel, Amend or Delete, on any DocType.

| DocType | Rights of `Hub Agent` | A person's final say |
| --- | --- | --- |
| Issue | Read, Create, Write | None needed: it is the contact log |
| Warranty Claim | Read, Create, Write | The Workflow: "Proposed" to "Open" (a person's own claim starts Open) |
| Task (a visit) | Read, Create, Write | The Workflow: "Proposed" to "Scheduled" (a person's own Task starts Scheduled) |
| Warranty Coverage, RMA | Read, Create, Write | Submit |
| Quotation, Sales Order, Material Request, Purchase Order, Stock Entry, Delivery Note, Sales Invoice, Purchase Receipt | Read, Create, Write | Submit |
| Item, Serial No, Customer, Supplier, Address, Contact, prices, accounts, warehouses, and the Support, Stock, Selling and Buying Settings | Read | The agent changes none |
| Comment | Read, Create | |
| Timesheet | None | It is the technician's own time |

An agent can also assign a record to a person: ToDo is open to every user in ERPNext. The rights are Custom
DocPerm rows, the same as the Role Permissions Manager makes. A DocType that has Custom DocPerm rows no longer
follows the standard permissions that an ERPNext update brings, so a change to ERPNext's own rows for these
DocTypes needs a look. A company app that wants the agent to do more (or less) adds its own rows for other
DocTypes: only the DocTypes in `service/agent_access/rights.py` are put back on every run.

The agent has no API key. Someone who may use it makes one in the user's form (**API Access**, Generate Keys).

**Review Workflows.** A record that cannot be submitted has no Submit to refuse, so Warranty Claim and Task get
a Workflow ("Warranty Claim Review", "Task Review"):

- The agent's new record starts in **Proposed**. Only a person's role moves it on: Maintenance User or Support
  Team for a claim (to **Open**), Projects User for a Task (to **Scheduled**). The agent has none of them.
- A record a person makes starts accepted, Open or Scheduled: only the agent's drafts wait for review. Frappe
  puts every new record in the first state and refuses any other, so the `after_insert` hook
  (`workflows.start_accepted`) moves it right after the insert. A user with the role `Hub Agent` counts as the
  agent. A Workflow a company made in place of this app's keeps its own first state.
- The transitions have **Allow Self Approval** on, so a person accepts a draft with the Approve
  button, also one that waits under their own name. The gate is the role, not who typed the record: the agent has none of those roles, so it can never
  accept a draft, its own or any other. A company that wants two people on every claim unticks Allow Self
  Approval in the Workflow. (A site made before this had it off: the patch
  `hub_erp.service.patches.let_people_accept_their_own_review` turns it on once, in the two Workflows this app
  made, and leaves any other Workflow alone.)
- ERPNext's own `status` fields are not touched. A state sets no `status`. The Workflow has **Don't Override
  Status** on, so a list and a form show the real status (Open, Work In Progress, Closed) and not the state.
  "Proposed" shows only while a draft waits: the state is Proposed and the status is still Open
  (`public/js/warranty_claim_list.js` and `task_list.js`, in `doctype_list_js`). A claim a visit closed never
  reads "Proposed".
- A record that was there before the Workflow starts in the accepted state, not in Proposed.
- The Workflows are setup data: made once for a DocType that has none, and not put back after a company
  changes them. A DocType that already has a Workflow keeps it, and the agent is then only as limited as that
  Workflow makes it. Support Team has no right on Warranty Claim in ERPNext, so a company grants it before
  its users can accept claims.

**The edit guard.** Frappe reads a Workflow state's "Only Allow Edit For" only in the browser, so an agent that
calls the API could change a record a person had accepted. The `doc_events` entry `"*"` runs
`edit_guard.refuse_agent_edit` on `validate`: a user with the `Hub Agent` role may save a change to a record
that has a Workflow only when the record's saved state names one of the user's roles as an editor. The seeded
states name people, so the agent cannot change a claim or a Task after it makes it, in "Proposed" or after.
It adds a Comment instead. A company that wants the agent to refine its own drafts adds `Hub Agent` as an
editor of "Proposed" in the Workflow. A person's save, and the first save of a new record, are not touched.
A submitted record needs no guard: Frappe lets only a user with Submit change it.
The agent cannot draft a child Task under a parent Task that is in a human-only state ("Proposed" or
"Scheduled"): when the child is saved, ERPNext saves the parent again, and the guard refuses that save. A
person sets the parent link.

**Trail.** The record's `owner` is the agent. Track Changes is turned on, with a Property Setter, for Warranty
Claim, Task, Quotation, Material Request and Timesheet, where ERPNext has it off, so every edit has a Version
row. A DocType that already tracks changes, or that has a Property Setter for it, is left alone.

**Checking it on a site.** `service/agent_access/__tests__/test_live.py` signs in as the agent and checks that
it drafts, cannot submit, cancel or delete, cannot move a claim or a Task out of "Proposed", cannot edit an
accepted claim or a submitted record, and that people can do each of those, a person included accepting the claim
or Task they made themselves. It is skipped where Frappe is not
installed. On a test site (`erp-app/test-site/test-site.sh`): `bench --site erp set-config allow_tests true`,
then `bench --site erp run-tests --module hub_erp.service.agent_access.__tests__.test_live`.

## Site setup

`site_setup.run.run` brings a site to the state the company app's hooks and the environment describe.
The company's site setup script runs it after it makes the site and installs the apps:

```sh
bench --site <site> execute hub_erp.site_setup.run.run
```

It first reads and checks every setting it needs: `hub_erp_company`, the brand keys, the external apps,
the S3 keys (only with the S3 app installed), the Hub's known API pair, the module map and the list of
company steps. A missing or wrong one stops it before it changes anything. Then it runs, in this order:

| Order | Step | Does |
| --- | --- | --- |
| 1 | `site_setup/wizard.py` | Finishes Frappe's first-run wizard with Frappe's own `setup_complete`: language, time zone, country, currency and the Company, from `hub_erp_company`. The fiscal year is the one that holds the day it runs: it starts on `fiscal_year_start` and ends the day before the next start (default: the calendar year). The chart of accounts is `chart_of_accounts` (default `Standard`). A site that finished it is left alone |
| 2 | `onboarding/` | Onboarding off: the step boxes on a module's page, and form tours. The wizard turns it on, so this runs after it, every time |
| 3 | `purchasing/` | On a site with ERPNext: the purchasing fields and defaults (see "Purchasing settings"), and the starting PO Email Template once (see "Purchasing"). The wizard makes the "Material Issue" Stock Entry Type, so this runs after it |
| 4 | `shop/` | On a site with Webshop: the shop's site defaults, the Website Theme "Hub Shop", the catalog rule's mark on Website Item and the order of the installed apps (see "Shop") |
| 5 | `help_menu/` | Hides the Help menu rows that open Frappe's About dialog or a Frappe or ERPNext page: About, Frappe Support, Documentation, User Forum, Frappe School, Report an Issue. Keeps System Health and every other row |
| 6 | `branding/` | The brand (see "Brand") |
| 7 | `external_apps/` | Writes `hub_erp_external_apps` into External Apps Settings (see "External apps"). Without it: the record holds no app |
| 8 | `hub_api/` | The Hub's API user and its role (see "Run the front door") |
| 9 | `module_access/` | With `hub_erp_module_access`: names the modules no role lists, then sets every enabled user's blocked modules. Without it: skipped |
| 10 | `s3/` | With the S3 app installed and `S3_BUCKET` set: the bucket. Without the app: skipped, and it says so |
| 11 | `hub_erp_setup_steps` | Each company step, in install order, then in the company app's own order. Each is called with the environment |

Each step changes only what differs, so a second run changes nothing. The wizard runs once per site,
so a change to `hub_erp_company` does not reach a site that finished it: change the Company in
ERPNext. A company step must keep the same rule: read and check its settings first, and change only
what differs.

Progress goes to stderr. The only line on stdout is `HUB_API_PAIR <key> <secret>`, printed when the Hub
API user got a new key; the setup script writes it to the Hub's `Auth:Erp:ApiKey` and
`Auth:Erp:ApiSecret`. On any failure the run undoes its unsaved changes, prints the error and exits
with status 1. The setup wizard saves its own work, so a run that fails after it leaves the wizard done.

## Brand

`branding/` puts the company's name and logo where Frappe shows its own: System Settings and Website
Settings' app name (the page title and the "Login to" heading), the logo as Website Settings' logo,
splash, banner and favicon, and as Navbar Settings' logo. With Frappe CRM installed, FCRM Settings'
brand name, logo and favicon too. The standard email footer ("Sent via ERPNext") goes off, and the
website footer ("Built on Frappe") becomes "© <name>".

The logo File is found by its content, not its name (Frappe stores `acme-logo.png` as
`acme-logo4343a0.png`), so a second run inserts no File and makes no upload. The brand comes from the
environment keys `BRAND_NAME`, `BRAND_LOGO_FILE` and `BRAND_LOGO_PATH` (see "Environment keys").

## Frappe's own links

The company's users see no link to Frappe's documents, forum, support or code. Two parts:

- Site setup hides the Help menu rows (`help_menu/`) and turns onboarding off (`onboarding/`).
- `public/js/hide_frappe_links.js` (hook `app_include_js`) patches the Desk in the browser. It drops
  About and Frappe Support from the avatar menu on the Apps screen (`/desk`), where Frappe writes them
  into `desktop.js` with no setting; empties the sidebar Help row's per-page docs links
  (`frappe.help.help_links`); and stops Desk drawing the docs links it reads from `documentation` on a
  DocType and `documentation_url` on a field and a Report: the Documentation row of a form, list, board
  and report menu, the Documentation button of an empty list, and the help icon and "View
  Documentation" card beside a field or table. It changes none of those values, so saving a DocType or
  a Report keeps them. Last, it takes links to Frappe and ERPNext hosts out of the page as it is drawn,
  for the ones written into a field's own text (a "Learn more" link goes, any other becomes plain
  text). Text being edited is left alone.

The script leans on how Frappe 16 builds those screens and patches no Frappe file. After a Frappe
upgrade, open the Apps screen's avatar menu, a form's menu (Item), a report's menu, an empty list and a
field and a table with a help icon, and check no Frappe link is back. CRM (`/crm`) is not covered.
The script is a public file of this app, so the image runs `bench build --app hub_erp` (see "Install
it in the ERPNext image").

## Module access

ERPNext has no link from a role to the modules it shows. `module_access/` adds one, from the company
app's `hub_erp_module_access`: each user sees the modules of their roles, plus the modules of `All`,
and every other module is blocked for them (`User.block_modules`, which the dock, sidebars,
workspaces, desktop icons and dashboards honor). System Manager sees everything. This is navigation
only: roles and DocType permissions are still the lock on the data.

A user sees the union of all their roles. A module that no role lists is blocked for everyone but
System Manager, and setup prints `Module access: no rule for ...`. Add it to the map to show it to a
role, or list it under `System Manager` to keep it for System Manager without the message.

When it applies:

- Every time a User is saved (`doc_events` User `validate`), so the rows save with the user. It runs
  after Frappe's own `validate`, which has copied a Role Profile's roles into the user. Saving a Role
  Profile saves every user on it, so a role change through a profile reaches the modules too.
- Site setup and every `bench migrate` (`after_migrate`) apply it to every enabled user, and save only
  the users whose blocked modules differ. A change to the map reaches the users on the next update.
- Administrator and Guest are never touched.
- **A Module Profile loses.** Frappe copies the profile's rows into the user in the same `validate`,
  then the map replaces them.

With no `hub_erp_module_access`, none of this runs: each user keeps the blocked modules they have, and a
Module Profile works as Frappe made it.

A company's `hub_erp_module_access` names modules, so it names **Hub ERP** only, where it named "Hub ERP" and
"Service" before. A map that still lists "Service" blocks the module again for the roles whose list lacks it on the next `bench migrate`. Hub ERP has no menu of its own, so blocking it
hides no screen: each screen sits in an ERPNext sidebar (see "Where the screens are").

## Where the screens are

The app has one Frappe Module, **Hub ERP** (`modules.txt`). It has no sidebar, workspace page or drawer tile
of its own. Its hook `code_only_modules` tells Frappe so and names the modules that carry its navigation:
Stock, Selling, Quality Management and Setup. A Hub ERP screen opens inside the sidebar that lists it.

`navigation/placements.py` says where each screen goes, in the places ERPNext v16 keeps that kind of work:

| Sidebar | Section | Screens |
| --- | --- | --- |
| Stock | main screens, after Delivery Note | Item Explorer, Exploded View |
| Stock | Reports | Same Spec Items |
| Selling | main screens, after Customer | Customer 360 |
| Quality | top, after Quality's own row | Service Desk (the Workspace) |
| Quality | Maintenance, after Maintenance Visit | Issue, Task, Warranty Claim, Warranty Coverage, RMA, My visits, Contractor Explorer, Contractor Offer |
| Quality | Reports | Installed Base, Service History |
| Quality | Setup | Issue Type, Issue Priority, RMA Type, Resolution Type, Warranty Component, Warranty Use, Service Skill, Contractor Assignment Rule |
| Setup | Settings | Item Explorer, Exploded View, External Apps, Shop Catalog, Shop Finished Good Filter, File Document Type |

Support is retired in v16: ERPNext hides its tile in the dock, and Quality's Maintenance section is where it
keeps Maintenance Schedule and Maintenance Visit, so the warranty and service screens sit with them.
Warranty Claim, Issue and Task are ERPNext's own DocTypes; Hub ERP adds their rows because no sidebar in view lists the first two, and a service agent should not have to look for Task in Projects.

`apply_navigation` (hook `after_install` and `after_migrate`) writes the rows as the site's layer of each
sidebar (a `Custom Sidebar` with no user, the layer the sidebar editor writes to), through the editor's own
calls `get_site_sidebar_layer` and `save_site_sidebar`. ERPNext's rows are never copied or changed, so an
ERPNext update reaches the site as it always did. A row the layer already holds is left where it is, hidden or
moved, so a second run writes nothing. When ERPNext no longer has the row a placement follows, the rows go at
the end of that sidebar. On a Frappe without sidebar layers the step does nothing.

## Usernames

With `hub_erp_first_name_usernames = True`, a new user's username is their first name in lower case,
letters only (`alan`), not Frappe's `alan_rice`. A user added later whose first name is taken gets the
first name + the first letter of the last name (`timt`); if that clashes too, the next letters of the
last name, then a number. The user who holds the first name keeps it. Only the first word of
first_name counts, and accents drop (`José` is `jose`). A username typed by hand on a new user is
kept. Administrator, Guest and `hub-api@erp.invalid` are left alone. The rule is
`usernames/username_rule.py`; the User `before_validate` hook is `usernames/apply.give_username`.

The hook names only new users. For a site that already has users when the company turns the rule on,
`usernames/apply.py` has two functions that the company runs once, from a patch of its own app:
`split_existing_names` splits a first_name that holds a whole name (`Alan Rice` is `Alan` and
`Rice`), and `apply_to_all_users` gives every user the username of the rule. Where two or more users
share a first name, each gets first name + last initial (`timw`, `timt`). Neither changes a user's id
(the email), roles or Person id. hub_erp runs neither by itself.

## S3

`s3/` works with Solufy's S3 app, `erpnext_s3_integration`, which sends attachments and backups to a
bucket. The company installs that app: it lists it in its `apps.json` (pinned to one commit, because
the fixes below lean on its code) and installs it on the site. On a bench or site without it, `s3/`
does nothing and raises no error: setup skips the bucket and says so, the request and job hooks do
nothing, and a call to the S3 app's `get_file` answers 404.

With the app installed and `S3_BUCKET` set, setup writes the bucket into S3 Integration Settings, with
attachments and daily backups to S3 and "delete from S3 on file delete" on. It also writes the backup
rule: a backup every day at 02:00 site time (`S3_BACKUP_CRON`), and the bucket deletes backups older
than 30 days (`S3_BACKUP_RETENTION_DAYS`). Setup sets them back when someone changes them in the UI.
Without `S3_BUCKET`, files stay on the site's volume; prod prints a warning.

The S3 app's source is not ours, so `s3/` fixes four of its behaviours from outside, wired in
`hooks.py`:

- **No ACL on uploads** (`s3/object_acl.py`). The app adds `x-amz-acl: public-read` to every public
  File. Backblaze B2 takes an ACL on PutObject only when it equals the bucket's own, and a private
  bucket gets a reply with no status line, which botocore reports as "Connection was closed before we
  received a valid response". `object_acl.install()` wraps `S3Client.setup_client` so the client it
  builds drops `ACL` from `PutObject` and `CreateMultipartUpload`. Public and private files both
  upload with no ACL, and the bucket's own setting decides who reads them. Keep the bucket private:
  backups are in it.
- **A private file needs the right to read it** (`s3/private_files.py`). `/s3/<key>` reaches
  `erpnext_s3_integration.api.get_file` (allowed for Guest), whose test for a private file is
  `not frappe.session.user`. Guest and every signed-in user pass that test, so anyone with the link
  got a presigned link. `override_whitelisted_methods` points that method at a wrapper that refuses a
  private file unless `frappe.has_permission("File", "read")` allows one of the Files with that URL:
  the owner, a user it is shared with, or a user who can read the record it is attached to. Guest is
  refused. Then it calls the S3 app's own method. The shop's drawings do not use `/s3/`: they are
  read on the server (`exploded_view/shop.py`).
- **A shared object stays** (`s3/shared_objects.py`). With "delete from S3 on file delete" on, the app
  deletes a File's object when the File is deleted, and does not look for other Files with the same
  `file_url`. Its keys come from the file's name and content, so an amended document's copied
  attachments, or one file attached twice, share one object. Frappe also gives a new File the URL of
  an old File with the same content, so an Exploded View's drawing SVG is shared by every import and by
  twin drawings. `shared_objects.install()` wraps the app's File `on_trash` so the object stays while
  another File has the same `file_url`. The File mixin `KeepsSharedObject` (`extend_doctype_class`)
  runs `install()` before each File's `on_trash` hooks, so the wrapper is there in every process that
  deletes a File, `bench execute` and scripts too. Without it, a bulk re-import from a script on
  2026-10-23 deleted 8 shared objects and 27 views lost their drawing.
- **No copy on the disk** (`s3/local_copies.py`). Frappe writes a new File's bytes to the site's
  `private/files` (or `public/files`) before the app's `before_insert` hook uploads them and points
  `file_url` at `/s3/<key>`. The app never deletes that copy, so each file was kept twice and the
  daily backup tarred every copy: on 2026-10-24 prod had 3,013 of them, 4.1 GB, all in S3 too. Frappe's
  older `file_manager.save_file`, which the Exploded View import uses, writes one more copy first. The
  File mixin `DropsLocalCopy` deletes both after the commit, when the File is on S3 and no other File
  row has that path. It keeps a public path the File was given (a page may link it), and deletes
  nothing on a rollback or on a site with files on the disk.

Frappe serves hooks from its Redis cache, so no process can count on importing `hooks.py`: `hooks.py`
runs `object_acl.install()` from `before_request` and `before_job`, and site setup runs it before its
first step. After an update of the S3 app, check the four again.

## App drawer

`app_drawer/` renames ERPNext's entry in the apps screen and the app switcher to **ERP**, and gives
ERP and CRM the Hub's icons: Lucide's `boxes` and `users` as a white glyph on the Hub launcher's tile
colour (`public/images/app_drawer/`, with Lucide's ISC licence). It does not edit ERPNext or CRM, and it
keeps each entry's route and permission check. An app that is not in `APP_BRANDS`
(`app_drawer/app_brands.py`) keeps its own entry.

| Where the drawer reads the list | How it is covered |
| --- | --- |
| `frappe.boot.app_data` (apps screen, app switcher) | `boot_session` hook |
| `frappe.apps.get_apps` (the whitelisted method, `/apps`) | `override_whitelisted_methods`: `get_branded_apps` |

Two reads are not covered, because Frappe has no hook for them:

- `frappe.boot.apps_data.apps`, which only the first-run setup wizard's intro draws. Site setup
  finishes that wizard in code, so nobody sees it.
- The `app_data` Frappe sends back after a workspace is saved, deleted or restored in the desk
  (`workspace_payload`). The drawer shows ERPNext's own name and logo again until the page reloads.

With Webshop installed, the drawer also shows a **Web Shop** tile to desk users (User Type "System User"),
after Frappe's own entries. It opens Webshop's `/all-products` page, and its icon is Lucide's `shopping-bag`
(`app_drawer/web_shop.py`, `public/images/app_drawer/web-shop.svg`). Website users do not see it.

The drawer also shows the external apps the user may open, after Frappe's own entries (see "External
apps"). This app owns the `get_apps` override, so the company app adds a tile through
`hub_erp_external_apps`, not through an override of its own.

The icons are public files of this app, so the image runs `bench build --app hub_erp`.

## External apps

An external app is an app the drawer opens in a frame inside ERPNext, such as Desk (Chatwoot) or the
Hub's chat. Its tile shows in the apps screen and the app switcher, with the ERPNext page head (the
title, Home, Open in new tab) above the frame. The company lists them in `hub_erp_external_apps`:

| Field | What it is |
| --- | --- |
| `app_id` | The last part of the tile's route, `/desk/external-app/<app_id>`. Lower case letters, digits and hyphens. Each once |
| `title` | The tile's name and the page title |
| `logo` | The tile's icon: `/assets/<app>/<path under the app's public folder>`. The company app ships its own icons |
| `url` | What the frame loads. `{hub_url}` and `{desk_url}` are the site config keys of those names, which `setup.apply` writes (see "Run the front door"). Send each one through the app's own sign-in page, such as `{hub_url}/signin?returnUrl=...`, so a shared computer never opens an app as the last person who used it |
| `roles` | A list of roles. A user needs one of them; Administrator needs none. None: Administrator only |

Site setup (step 5) checks the list and writes it into the External Apps Settings record, a Single
DocType with one External App row per app. The list is code: a row added by hand in the record is gone
after the next setup run, and a record that already holds the list is not saved. Setup stops before it
changes anything on a field it does not know, roles that are not a list, an `app_id` that is not lower
case letters, digits and hyphens or is there twice, no title or URL, or a placeholder other than
`{hub_url}` and `{desk_url}`. Saving the record in the desk runs the same checks.

What a user sees:

- **The tile** shows only for a user with one of the app's roles, and only while the site config has
  every address its `url` names, so no tile shows before `setup.apply` ran. The boot
  entries are added in `extend_bootinfo`, which Frappe runs after it reads the cached boot, so a change
  to the record or the site config reaches a signed-in user on the next page load. `get_apps` adds the
  same entries.
- **The page** `external-app` (`hub_erp/page/external_app/`) asks
  `hub_erp.external_apps.apps.get_external_app` for the app's title and address on every visit, and
  shows "You do not have access to this app." when the user lacks the role. Each app's frame is built
  once and kept, hidden, while the user is elsewhere in the desk, so going back to an app does not
  sign the user in to it again (Desk starts a new session on every sign-in).
- **Sign-out** (`public/js/sign_out_fan_out.js`): when a user signs out of ERPNext, the desk first loads
  the Hub's `<hub_url>/desk/sign-out-chat` and, with `desk_url` set, Desk's `<desk_url>/hub/sign-out` in
  hidden frames, and waits up to 3 seconds for each. So a kept frame does not stay signed in. The Hub's
  page runs on the Hub's origin, the one Open WebUI keeps its sign-in on: it posts `POST /api/v1/auths/signout`
  (Open WebUI v0.12.3 signs out only on POST) with the token the app keeps in `localStorage`, then removes
  that token. Without Redis, Open WebUI does not revoke the token on the server (`invalidate_token` writes
  a revocation key only when Redis is set), so a copy of the token stays valid until it expires.
  A site without front-door setup signs out of ERPNext only.

The page and the script are files of this app, so the image runs `bench build --app hub_erp`.

### Moving the DocTypes from the company's own app

A company whose own app already holds the DocTypes External App and External Apps Settings and the page
`external-app` (SpiritAI's `spirit_custom` did) moves them to this app with no patch. The names of the
DocTypes, their fields and the page are the same here, so Frappe's `bench migrate` takes them as this
app's: it sets their module to "Hub ERP", and the record, its rows and the `/desk/external-app/<app_id>`
routes stay as they are.

Ship both changes in one deploy, and run `bench migrate`:

1. Take the Hub Core release with `external_apps/`.
2. In the company app, delete the two DocType folders, the page folder and the code that served them,
   and move the app list into `hub_erp_external_apps`. Take out its own `extend_bootinfo` for the tiles,
   its `get_apps` entries and its sign-out script: this app now does those.

When the company app still has its copies, the last installed app's files win: `bench migrate` puts the
DocTypes back in the company's module, and the company's code and this app's both serve the tiles. The
data is not lost, and the next `bench migrate` after the company app drops its copies moves them to
"Hub ERP" again. Then run site setup, which finds the record already holds the list and saves nothing.

## Purchasing

`purchasing/` adds the supplier-facing half of a purchase order to ERPNext: who a PO is mailed to, the
Excel that goes with it, and a "Sent" state. It adds fields and a button and changes no native field.
`required_apps` names `erpnext`, so ERPNext installs first.

| Where | Field | What it is |
| --- | --- | --- |
| Contact, top section, after `email_id` | `purchase_order_email` (Select: blank, To, CC) | Marks a Contact of a supplier as a recipient of the PO email. Blank: not added automatically; the PO's own Supplier Contact still gets it unless marked CC |
| Purchase Order, top section | `sent_to_supplier_on` (Datetime), `sent_to_supplier_by` (Link User) | Read-only, not copied by Duplicate or Amend, shown only once set. "Send to supplier" fills them |
| Buying Settings, section "Purchasing" (`hub_erp_purchasing_section`) | `po_excel_template` (Attach) | The .xlsx that "Send to supplier" fills. Empty: the blank template hub_erp ships |
| Purchase Order, DocType property | `default_email_template` (ERPNext's own, in Customize Form) | The Email Template whose subject and body the PO email uses. Set once, to the starting template, by `purchasing/email_template.py`. A user changes or clears it in Customize Form > Purchase Order > Default Email Template. Empty: "Send to supplier" refuses and names that place |

`purchasing/custom_fields.py` declares the fields with the purchasing settings, and
`purchasing/apply.py` makes them on `after_install` and every `bench migrate`, so a second run changes
nothing. `po_excel_template` is the last field of the one "Purchasing" section of Buying Settings.

`purchasing/email_template.py` runs after them, from the same `apply_purchasing`, and only once. It makes
one starting Email Template, "Purchase Order to Supplier" (for Purchase Order, with Jinja such as
`{{ name }}`, `{{ supplier_name }}`, `{{ transaction_date }}` and `{{ schedule_date }}`) when no Email
Template has that name, and, in the same step, sets Purchase Order's `default_email_template` to it with a
DocType-level Property Setter (`Purchase Order-main-default_email_template`, the one Customize Form
writes) when there is none. Then it records the site default `hub_erp_po_email_template_made`. From then
on it never makes the template again, even when a user renames or deletes it, and never touches the
Property Setter: a user who changes or clears the Default Email Template in Customize Form keeps that
choice. A template or a Property Setter that exists before the first run is left as it is.

**Send to supplier.** A draft Purchase Order (docstatus 0) shows the button. It saves an unsaved form
first, then calls `hub_erp.purchasing.send_to_supplier.send_to_supplier`, which:

1. works out who to mail (see "Who gets the email" below), and refuses unless the user can write the PO,
   the PO is a draft, there is someone in To, and Purchase Order has a Default Email Template (the
   message names Customize Form > Purchase Order > Default Email Template);
2. builds the Excel and attaches it to the PO as a private file;
3. renders the Default Email Template's subject and body (its HTML body when "Use HTML" is set) against the PO with
   Frappe's own `get_email_template`, then mails it with `frappe.core.doctype.communication.email.make`: To and CC from step 1,
   sender = the email address of Buying Settings' Fixed Outgoing Email Account when set, else the account
   Frappe picks;
4. sets `sent_to_supplier_on` and `sent_to_supplier_by` and gives the PO a new `modified`, so a form opened before the send must reload before it can save.

**Who gets the email** (`purchasing/recipients.py`) comes from ERPNext's own Contacts, and the mark wins.
To is every Contact linked to the PO's supplier (a Dynamic Link to that Supplier) whose Purchase Order
email is To. CC is every such Contact whose Purchase Order email is CC. The PO's own Contact
(`contact_email`, which ERPNext fills from the PO's Supplier Contact, `contact_person`) is in CC when that
Contact is marked CC, and in To otherwise. An address is listed once (case does not matter), an address in
To is never also in CC, and a Contact with no email is skipped. A Contact of another supplier is never
used. With nobody in To the send is refused: "set the PO's Supplier Contact to one not marked CC, or mark
a Contact of the supplier as To".

A PO may be sent again: the form asks first, and a second send mails again and stamps again. Editing a
sent draft is not blocked.

**The Excel** (`purchasing/po_excel.py`) is the first sheet of `po_excel_template`, or of
`public/files/po_excel_blank.xlsx`, which is also served at `/assets/hub_erp/files/po_excel_blank.xlsx`
for the owner to download and change. The builder finds the first row with a known header (within the
first 50 rows) and writes one row per PO line under it. A column is matched by its header text, trimmed,
upper or lower case. The known headers are:

| Header | Value |
| --- | --- |
| `PO`, `PO Date`, `Supplier` | The PO's name, its date, and the supplier's name |
| `Item Code`, `Item Name`, `Qty`, `UOM` | The line's, in the line's own UOM |
| `Supplier Part No` | The line's `supplier_part_no` (ERPNext copies it from Item Supplier) |
| `Supplier Part Name` | Item Supplier's `supplier_part_name` for this item and supplier. Empty when that field does not exist |
| `Required By` | The line's date, else the PO's |

An unknown header stays empty. There is no price in the data the builder gets, so a template with a
`Rate` or `Amount` header gets none: the rate stays inside ERPNext. A new layout is a settings change:
attach the file in Buying Settings. The template is read with the File's own `get_content`, so check
that on a site that keeps files in S3 before relying on an uploaded layout.

**States.** There is no Workflow. A draft PO with `sent_to_supplier_on` shows "Sent" and one without it
shows "Draft", in the list and on the form (`public/js/purchase_order_list.js`, loaded after ERPNext's own
list script, which still answers for every submitted PO). Submitting the PO is "Confirmed".

## Supplier PI

A supplier's PI (proforma invoice) lives on ERPNext's own **Supplier Quotation**; there is no PI DocType.
`quotation_number` is the PI number and `transaction_date` is the PI date. `supplier_pi/` adds four small
pieces, made on every install and migrate by `supplier_pi.apply.apply_supplier_pi` (a second run changes
nothing). It changes no ERPNext field; the one native field it opens is `supplier_part_no` (see below).

**1. The Item from the supplier part number** (`item_codes.py`, Supplier Quotation `before_validate`). A line
with a Supplier Part Number and no Item gets the one Item whose Suppliers table (Item Supplier) has that part
number for the quotation's supplier. The number is matched without regard to case or the spaces around it.
When no Item has it, or more than one does, the line stays empty and the save stops with one message that names
every such row (and, for two Items, both): ERPNext needs an Item on each line, so a person picks it in the row.

**2. `purchase_order`** (Link, Supplier Quotation, after Supplier Name). A quotation with a Purchase Order is a
PI and is checked on every save; one without is an ordinary quotation and is left alone (its lines lose any
check columns). The PO must be the quotation's supplier's. The form lists only that supplier's POs that are not
cancelled.

**3. The check columns** on Supplier Quotation Item, in a "PI check" section. The check writes the first five;
a person writes `decision` and `note`.

| Field | Is |
| --- | --- |
| `po_qty` | The PO's quantity of the item, in the line's unit. The lines of one item add up on both sides, in stock units |
| `list_rate` | The price list's rate in the PI's currency. 0: the list has no price for it |
| `change_pct` | (`rate` - `list_rate`) / `list_rate` x 100. 0 while there is no list rate |
| `result` | One of the six results below |
| `decision` | Accept, Add to PO, Remove from PO or Ask supplier. Cleared on the next check when it does not fit the result |
| `note` | Free text |

The price list is the supplier's `default_price_list`, else Buying Settings' `buying_price_list`. `list_rate` is
the rate ERPNext's own lookup (`erpnext.stock.get_item_details.get_price_list_rate_for`) gives for the line's
item and unit: the Item Price of this supplier, or of no supplier, valid on the PI date. Its price list
currency is converted the way ERPNext converts a line's price list rate. The tolerance is Buying Settings'
`pi_price_tolerance` (percent, either way). The result of a line is the first that fits:

| Result | When | Decisions |
| --- | --- | --- |
| Not on PO | The PO has no line for the item | Add to PO, Ask supplier |
| Qty differs from the PO | The quantity (in stock units, the line's item over all its lines) is not the PO's | Accept, Ask supplier |
| Price over tolerance | `change_pct` is beyond the tolerance, or there is no list rate to compare with | Accept, Ask supplier |
| Price within tolerance | `change_pct` is not 0 and inside the tolerance | none |
| Match | `change_pct` is 0 | none |
| Missing on PI | A PO item the PI has no line for: the check adds a line with quantity 0 | Remove from PO, Ask supplier |

A Missing on PI line has the PO line's item and unit, quantity 0 and rate 0. It goes away by itself once the
PI has a line for the item, and keeps its decision and note while the PI lacks it. A quotation with Missing
lines saves although ERPNext refuses a quantity of 0: `before_validate` lets those lines through (and still
refuses 0 on every other line, unless Buying Settings allows it in Supplier Quotations: ERPNext's own
`before_validate`, which runs first, reads that option into the quotation's `allow_zero_qty` flag).
A draft with a Purchase Order shows "Check again" (`public/js/supplier_quotation.js`), which saves the form
and checks it, or checks it again when nothing was changed. The "Apply" button applies the decisions to the
PO and the Item Prices (see "Apply a supplier's PI").

**4. Data Import.** The PI comes in with ERPNext's own Data Import of Supplier Quotation; no code reshapes
the file. Pick the columns Supplier, Company, Date, Quotation Number (the PI number), Purchase Order, and for
the lines Item Code, Supplier Part Number, Quantity and Rate. Checked on a live site:

- A line with a Supplier Part Number and an empty Item Code imports when exactly one Item has that number for
  the supplier (piece 1), and is checked on import. Any other such line fails its quotation with the message of
  piece 1 in the Data Import log, where "Export errored rows" gives the file back.
- A value in the Item Code cell that is no Item (for example the supplier's number put there) is what Data
  Import's value mapping works on: the Preview step lists it, and the person picks the Item or skips the row.
  Frappe does the mapping before any save, so it covers numbers piece 1 cannot place, such as one number on two
  Items.
- `supplier_part_no`, which ERPNext hides and makes read-only on a line, is shown and made editable once so a
  person can read and type it on the form (three Property Setters on Supplier Quotation Item
  `supplier_part_no`: `hidden` 0, `read_only` 0, `in_list_view` 1). Data Import offers it either way. The site
  default `hub_erp_pi_part_no_field_opened` records it, so a later change in Customize Form stays.
- ERPNext's "Auto insert Price List Rate if missing" (Stock Settings, on by default) adds an Item Price at a
  line's rate while a Supplier Quotation is validated. For a PI that would write unchecked prices into the list
  and then match them, so `supplier_pi/no_price_insert.py` makes that one step add nothing for a Supplier
  Quotation that has a `purchase_order`, Data Import included. It wraps ERPNext's `insert_item_price` (before
  every request and background job, as the S3 fixes are installed); the setting itself is not changed, and a
  plain quotation, a Sales Order or a Purchase Order add their Item Price as before. A form asks ERPNext for a
  line's details with only the quotation's name, so for it the saved quotation is read; an unsaved new
  quotation is not yet a PI.

## Apply a supplier's PI

A supplier's PI is an ERPNext **Supplier Quotation** (see "Supplier PI"). The
check writes, on each line, `result`, `po_qty` and `list_rate`; a person chooses a `decision` for the lines
that need one; the quotation's `purchase_order` names the draft PO it is for. The **Apply** button
(`public/js/supplier_quotation_apply.js`; `purchasing/pi_apply.py`) then settles the PO. It needs the PI
number (the quotation's `quotation_number`), a draft PO of the same supplier, and the user's write right on the PO. The Supplier
Quotation may be a draft or submitted, and Apply does not change it.

Apply refuses while any line's `decision` is **Ask supplier**, and nothing is written. Otherwise each line
gets one of these (`purchasing/pi_decisions.py`). Apply needs each item on one line of the PO and one line
of the PI. ERPNext refuses an item twice in one document only while Buying Settings' "Allow Item to be added
multiple times in a transaction" (`allow_multiple_items`) is off. ERPNext's setup wizard turns that setting
on, so a user may put one part on two lines. When an item is on two lines of the PO or of the PI, Apply
refuses and names the item, before it writes anything. Merge the lines into one, then apply again.

| Line | Result and decision | Apply does |
| --- | --- | --- |
| Taken | `Match` or `Price within tolerance`, no decision | Records the price, sets the PO line's rate, points the PO line to the PI line. The quantity is not touched |
| Accepted | Decision `Accept` | The same, and sets the PO line's quantity to the PI's |
| Added | `Not on PO` and `Add to PO` | Adds a PO line (item, unit, quantity, rate, the PO's required-by date) and does the same |
| Removed | `Missing on PI` and `Remove from PO` | Removes the item's PO line |
| Open | Anything else (for example `Price over tolerance` with no decision) | Leaves the line and its PO line as they are, and the PO line not pointed to the PI |

A PI line must be in the unit of its PO line, else Apply refuses and names both units: Apply converts
no quantity or price.

**Prices.** A price is never overwritten: each accepted price is a new **Item Price** row on the supplier's
price list (the supplier's Default Price List, else Buying Settings' buying price list, the one the check
reads), for the item, the line's UOM and the supplier, with `valid_from` = the PI's `transaction_date`.
The supplier's row that was in force on that date gets `valid_upto` = the day before, saved as a document, so
ERPNext keeps a Version. ERPNext's lookup takes the newest row valid on the date, so a date before the PI finds
the old price and a date from the PI on finds the new one. A price that is the one in force already writes
nothing, so pressing Apply again is safe. A different price on a day that already has one is refused. A PI
dated before a later price ends its own row the day before that price starts. The price list must be an enabled
buying list in the PI's currency, else Apply refuses. ERPNext's `before_save` puts the supplier in an Item
Price's `reference`, so the PI goes in `note` ("PI <number> (<quotation>)"). Stock Settings'
`update_existing_price_list_rate` is left as it is.

**The PO.** Apply writes the PI's number and date in the PO's `order_confirmation_no` and
`order_confirmation_date`, and the quotation and its line in each settled PO line's `supplier_quotation` and
`supplier_quotation_item`. ERPNext checks those links when the PO is saved (same supplier, currency, item,
UOM and conversion factor). When no line is open and every PO line has a PI line,
Apply submits the PO: **Confirmed**. Otherwise it saves the draft, and the message names the items still to
decide; decide, then press Apply again. It all runs in one request, so a refusal leaves nothing behind.

## Service: warranty coverage

The first part of the service side (warranty, warranty claims, field service, RMA). A company starts from it
and adds its own rules. ERPNext keeps a unit's warranty in two dates on the **Serial No**, and they do not
last: any return erases them, a second delivery starts them again, and nothing records an extended warranty.
So the coverage is its own record, a submitted **Warranty Coverage**, and the Serial No's fields are only a
copy of it. ERPNext's own Warranty Claim reads that copy and keeps working. No ERPNext field is hidden or
changed. Its DocTypes and reports are in the module **Hub ERP**, with the rest of the app; its screens are rows in
ERPNext's Quality, Stock and Setup sidebars (see "Where the screens are").

**Warranty Coverage** (submittable, `WC-.YYYY.-`). Submit makes it active; cancel voids it, with a reason; a submitted
coverage is never deleted (see "Drafts" below), and Amend works.

| Field | Is |
| --- | --- |
| `serial_no`, `item_code`, `customer` | The unit, its product and its owner. A coverage is for one unit; it cannot be submitted without `serial_no` |
| `coverage_item` | What gives the coverage: the product itself for its standard warranty, or the plan Item that was sold. The Item Group of a plan Item is its type, so there is no list of types |
| `use` | The Warranty Use the `coverage_item`'s terms are read for (see "Warranty components" below). Empty: the use for the customer's Customer Type, else the first use its terms name; for a dealer (a Customer in the dealer group), always the first use |
| `start_date` | The day the coverage starts |
| `components` | Table of **Warranty Coverage Component**: `component`, `end_date`, `lifetime`. Until when the coverage covers each component of the unit, the default Parts and Labor among them. Filled when empty from the `coverage_item`'s terms for the `use`, counted from `start_date`. A coverage with no component is refused |
| `source_doctype`, `source_name` | The Delivery Note, Sales Invoice or other document that made it. Empty: made by hand |
| `source_detail` | Read-only: the line of that document that made it (a Delivery Note Item or Sales Invoice Item name, like ERPNext's `so_detail`). A credit note row's `sales_invoice_item` is matched against it |
| `status` | Read-only: Active until the latest end date of all its components has passed, then Expired (the daily job); a lifetime component keeps it Active. Void after a cancel |
| `void_reason` | Needed to cancel: type it on the submitted coverage, save, then cancel. `coverage.void` sets it for you. A draft has none, so an amended coverage asks for a new reason |

**Custom fields** (made by `service.apply.apply_service` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Item, after `warranty_period` | `warranty_labor_period` (Data) | Days of labor covered. Blank: the same as `warranty_period`; 0: labor is not covered |
| Item, Sales tab, after `max_discount` | `is_warranty_plan` (Check), `plan_parts_period` (Int), `plan_labor_period` (Data) | An extended warranty plan, sold on a Sales Invoice. Its periods are **totals from the start of the unit's warranty**, not extra days. Blank labor: the same as parts |
| Sales Invoice Item, after `item_name` | `covers_serial_no` (Link Serial No), and a hidden `is_warranty_plan` | The unit a plan line covers |
| Support Settings, section "Warranty and Service" | `warranty_starts_on` (Delivery date, the default, or Invoice date) | Which document starts a standard warranty. The default goes in only where nobody saved the setting |
| Company, after `default_expense_account` | `warranty_expense_account` (Link Account, Expense) | Where the cost of parts given under warranty is posted. Nothing reads it yet |
| Serial No, after `customer` | `installed_at` (Link Address), `installation_date` (Date), `installation_note` (Link Installation Note, read-only) | Where and when the unit was installed (see "Service: installed base") |
| | `dealer` (Link Customer, label "Sold Through"), `shipped_on` (Date) | The dealer the unit was sold through, and the day it left the company (see "Service: dealers") |
| Support Settings, section "Dealers" | `dealer_group` (Link Customer Group) | Who the dealers are (see "Service: dealers") |
| Item, Sales tab, after `plan_labor_period` | `warranty_terms` (Table of **Item Warranty Term**), in a section "Warranty Terms" | The Item's warranty, component by component (see "Warranty components") |

**Warranty components** (`service/terms.py`, `rule.py`). A warranty covers the parts of a unit on different terms: three years of
parts, two of labor, the frame for life. Hub Core keeps that as a generic structure; which components and uses there are is a
company's data.

| DocType | Is |
| --- | --- |
| **Warranty Component** (`component_name`, `kind`, `is_default`, `items`, `item_groups`) | One part of a unit a warranty covers on its own terms, or the labor to repair it. `kind` is Parts or Labor. One component of each kind is the default: ticking it on one unticks it on the other; the default cannot be unticked, moved to the other kind or deleted. Hub Core makes "Parts" and "Labor" once, each the default of its kind (`terms.seed_components`, on every install and migrate; a component of that name is not made again). A Parts component lists the spare parts it covers in **Items** and **Item Groups** (see "The parts of a component") |
| **Warranty Component Item** (rows of `items`) | `item_code`, `item_name` (fetched), `is_excluded` |
| **Warranty Component Item Group** (rows of `item_groups`) | `item_group`, `is_excluded` |
| **Warranty Use** (`use_name`, `customer_type`) | How a unit is used when the terms differ by use, such as home or business use. `customer_type` (Company, Individual or Partnership, as ERPNext's Customer Type) is the buyer this use is for. Hub Core makes none |
| **Item Warranty Term** (rows of Item `warranty_terms`) | `component`, `use` (empty: any use), `days` (Int) or `lifetime`. A component has one row for each use and one for any use (`terms.check_terms`, a `validate` hook of Item) |

- **The terms of a use** (`rule.terms_of`). A coverage for a use takes that use's rows and, for a component the use has no row of
  its own for, the row for any use. A use's row with 0 days takes the component out of that use. With no use given (a delivery, an
  invoice, a plan, another system), the coverage takes the use whose `customer_type` is its customer's Customer Type
  (`rule.use_for`), else the first use the table names. A coverage for a dealer (a Customer in the dealer group, see "Service:
  dealers") takes the first use the table names, whatever the dealer's Customer Type is: a dealer resells the unit, so it is not the
  user. A delivery or an invoice to a dealer makes no coverage; the owner's coverage starts when they register the unit, with the
  use they pick. A coverage made for a dealer (a plan sold to a dealer, or one made by hand) keeps the first use and stays the
  dealer's when the owner registers. The Register dialog asks for the use.
- **An Item with no terms** gives its two old periods to the default components: `warranty_period` (or a plan's `plan_parts_period`)
  to the default Parts and `warranty_labor_period` (or `plan_labor_period`) to the default Labor. An Item set up before terms keeps its
  warranty, and an Item a company sells with only those two fields needs no terms.
- **Parts and labor are rows.** A coverage keeps no end date of its own: what it says of parts and of labor is what its Components rows
  of the default Parts and Labor say. Every reader (claims, Send items, billing, RMA, the Serial No copy, the history, the reports)
  reads those rows. A lifetime component has no end date and covers while the coverage is not void.
- **The answer** (`coverage.resolve`) still says parts and labor (a lifetime default covers with no date), and lists every other
  component the coverage names with its own date, or lifetime. Two coverages never add up: per component the latest end wins, and
  lifetime wins over any date.
- **The coverage view** (`coverage.view`, drawn by `public/js/service_coverage.js`) is the same on the Issue, the Warranty Claim, the
  Warranty Coverage form and the Register dialog. First one short status line with a coloured dot: "Covered" (every component),
  "Partly covered: 6 of 8 parts" or "Not covered". Under it a frappe-ui list (`frontend/src/pages/coverage_list/`, see "The
  frappe-ui pages"), one row per component: Component, Covered until ("Lifetime" for life) and Status, a badge (Covered green,
  Lifetime blue, Ended grey); an ended row is grey, and the covered rows come first. On the claim the list is folded under
  "See parts". On a phone a long component name is cut short; the date and the badge keep their width. Facts about a unit are label and value lines, and each
  warning is its own yellow alert (`unit_facts_html`). The Warranty Coverage form shows what that one coverage says
  (`coverage.coverage_view`); one that starts on a day to come shows what it will say on its first day, and a voided one shows
  "Not covered".
- **The sentence** (`claims.coverage_line`) says the same in words, for an RMA line and a company app: "Parts covered until
  01-05-2029. Labor coverage ended on 01-05-2026. Frame: lifetime. Motor: lifetime. Deck covered until 01-05-2034."
- **A claim line** is covered by its Item's own component when the unit's coverage names it (see "The parts of a component"),
  else by the default Parts. It starts
  Covered as that coverage says, and a Covered line the coverage does not cover needs the approver's override (see "Service: the
  warranty gate"). Send items prices its lines by the same rule.
- **The parts of a component** (`service/components.py`, the rule in `component_rule.py`). A Parts component lists its spare parts as
  ERPNext's Pricing Rule does, in two tables, **Items** and **Item Groups**, each row with **Is Excluded**. A part listed in a
  component's Items is in that component, whatever its group. Else it is in the component that lists its Item Group or a group above it,
  unless that component excludes the part, its group or a group above it. A part in no component is covered as the default Parts
  component says, so the list can be filled bit by bit. So is a part whose component the unit's coverage does not name (a model whose
  Warranty Terms have no row for it, or a coverage made before the component was): mapping a part takes no free part away. A part is in **one** component at most: the save of a component is refused
  when it would list an Item another component lists, or an Item Group another component reaches (the same group, or one above or
  below it that is not excluded), and the message names the other component. A Labor component lists no parts. No field is added to
  Item.
- **Known limit: the Serial No copy.** ERPNext keeps one `warranty_expiry_date` on a Serial No. It is the latest end of the default
  Parts and Labor; ERPNext's one date cannot say "the frame for life". The coverage view says it.

**What makes and voids coverage** (`service/sales.py`):

- A **Delivery Note** makes one standard coverage for each serial it delivers whose Item gives a warranty (terms, a warranty period
  or a labor period), when `warranty_starts_on` is Delivery date. A **Sales Invoice** that updates stock does the same. A Sales Invoice
  that does not update stock does it for the serials on the Delivery Notes it bills, when the setting is Invoice date (a line
  billed for part of a Delivery Note line takes that many units, the ones without coverage first). With Invoice date, a Delivery
  Note made from an invoice billed before it makes the coverage of those lines, from that invoice's posting date. Otherwise the
  start is the posting date of the document that makes it. The parts of a Product Bundle (Packed Items) count.
- A document **to a dealer** (a Customer of the dealer group) makes no standard coverage: the warranty starts when the end customer
  registers the unit. What it writes on the unit is in "Service: dealers".
- A **plan line** (an Item with `is_warranty_plan`) on a Sales Invoice makes a plan coverage of the unit in `covers_serial_no`, or,
  when that is empty, of the one unit on the invoice. It starts when the unit's standard warranty started (else on the invoice
  date). With no unit, or with more than one, it is a **draft** with no serial for a person to finish. One plan line covers one unit:
  sell two plans as two lines.
- The unit is covered until the **latest** end date of its coverage. Two coverages never add up.
- A **sales return** (a Delivery Note return, or a Sales Invoice return that updates stock) voids every coverage of the
  units it takes back, standard and plan (Q7 of the design: a refund ends the coverage). A credit note for a plan line voids the plan coverage
  that line made: a credit row's `sales_invoice_item` (ERPNext fills it when the credit note is made from the invoice) is the
  coverage's `source_detail`. A credit row with no `sales_invoice_item` (a credit note typed by hand) refunds **every** plan of
  that Item on the invoice, whatever unit it covers.
  A unit that was not returned keeps its coverage when it changes hands: coverage follows the serial (a support user moves it on purpose with "A second owner", below).
  Cancelling the return does not bring the coverage back; amend the voided coverage.
- **Cancelling** a Delivery Note or a Sales Invoice voids the coverage it made. The desk's "Cancel All" dialog leaves Warranty
  Coverage out (`auto_cancel_exempted_doctypes`), since the cancel voids it with a reason.
- **Drafts.** A submitted coverage is never deleted; it is voided with a reason. A *draft* coverage never became coverage: when
  its document is cancelled, or a credit note refunds its plan line (by the same rule as above, so a row with no
  `sales_invoice_item` takes every draft of that plan on the invoice), the draft is deleted. Frappe keeps it in **Deleted
  Document**, where it can be restored.
- A coverage is made by the system whatever the user's rights are, so a Stock User's delivery still makes it.

**The Serial No copy** (`coverage.restamp`). After every coverage change, after every Stock Ledger Entry of the serial (a
`doc_events` hook on Stock Ledger Entry, which runs after ERPNext's own update of the Serial No), and in a daily job
(`coverage.restamp_all`, which also ends the coverage whose last day has passed), the Serial No gets
`warranty_expiry_date` (the latest end date of the default Parts and Labor of its submitted coverage; empty when none is left), `maintenance_status` (by
ERPNext's own rule, so it is never blank or stale) and `customer` (the customer of the coverage that started last). A unit that has
never had a coverage is left as ERPNext has it, so units delivered before this app was installed keep their dates. `modified`
of the Serial No does not change. So a unit that is received into stock and sent back (ERPNext erases its dates on any move that is not a
delivery) gets its dates back.

**The API for a company app** (`hub_erp.service.coverage`):

| Function | Does |
| --- | --- |
| `resolve(serial_no, on_date=None)` | A `CoverageAnswer`: `parts_covered_until`, `labor_covered_until`, `parts_covered`, `labor_covered` on that day, `parts_lifetime`, `labor_lifetime`, `components` (a `ComponentAnswer` for every other component: `component`, `covered_until`, `covered`, `lifetime`), and the names of the coverages that cover it. Only submitted coverage that has started counts. Every screen uses this one rule |
| `register(*, coverage_item, start_date, serial_no=None, customer=None, source_doctype=None, source_name=None, source_detail=None, submit=True, use=None, components=None)` | Makes a coverage and returns its name, for example from the sync of another system's invoices. `components` are its Components rows (`component`, `end_date`, `lifetime`); with none, the Item's terms for `use`. With `submit=False` it stays a draft |
| `view(answer)` | What the coverage screens draw of an answer: `status` (covered, partly or none), `covered`, `total` and `rows` (`component`, `covered_until` as an ISO date, `covered`, `lifetime`), the covered rows first |
| `void(name, reason)`, `void_serial(serial_no, reason)`, `void_by_source(source_doctype, source_name, reason, coverage_item=None, source_detail=None)` | Cancels coverage with a reason. `void_by_source` also deletes the matching drafts |
| `move(from_serial, to_serial, reason, source_doctype=None, source_name=None)` | A replacement unit takes over the coverage of the unit it replaces, with the **same use and end dates**, component by component; the old coverage is voided. The new coverage's source is the given document (empty when none). When an earlier move with the same `reason` already voided the old coverage, the new unit takes that voided coverage's dates (it stays voided). The RMA uses it (see "Service: RMA") |
| `transfer(serial_no, to_customer, reason)` | The unit's coverage follows it to its new owner, with the **same dates**: each submitted coverage is made again for `to_customer` (same Item, use, start and end dates for each component, and source) and the old one is voided with "Transferred to <customer>: <reason>". A voided coverage stays voided. See "A second owner" |

**A second owner** (`service/transfer.py`, `public/js/serial_warranty.js`). A unit that was resold or given away is the new owner's to
use, and a support user decides what happens to its warranty. Both actions are on the Serial No form under **Warranty**, ask for a reason,
and need the right to change the Serial No and to cancel a Warranty Coverage, and to create one for a transfer (Support Team, Stock Manager,
Sales Manager and System Manager have them). The reason stays in the voided coverage's Void Reason and in a Comment on the Serial No.

| Button | Does |
| --- | --- |
| Transfer to New Owner (`transfer_unit(serial_no, to_customer, reason)`) | The unit's `customer` becomes the new owner, and its coverage follows with the same dates (`coverage.transfer`). The old owner's installation record is dropped, as for any unit that leaves the customer of its Installation Note. The unit keeps its `dealer`. A unit that has no coverage left (it was voided, or never had one) only changes owner. Refused: a unit with no owner (register it instead), a unit still in stock, the owner it has already |
| Void Warranty (`void_warranty(serial_no, reason)`) | Voids every submitted coverage of the unit, standard and plan. The unit keeps its owner and has no warranty. Refused when it has none. Shown only while the Serial No has a warranty end date |

Neither action brings a voided coverage back: to give a unit a warranty again, register it again or make a Warranty Coverage by hand.

**Permissions.** Warranty Coverage may be read by Stock User, Sales User and Maintenance User, and created, changed,
submitted and cancelled by System Manager, Stock Manager, Sales Manager and Support Team. Warranty Component and Warranty Use may be
read by Stock User, Sales User, Maintenance User and Support Team, and kept by System Manager and Item Manager.

## Service: intake and order

The second part of the service side. A customer's report is ERPNext's **Issue**; the order to put the unit right is
ERPNext's **Warranty Claim** (Odoo's repair order). Both now know the unit and what its coverage says (see "Service:
warranty coverage"). No ERPNext field is hidden or changed, and no Frappe Helpdesk: Issue is the ERP's ticket, and the
Desk (Chatwoot) stays where the conversation is.

**Custom fields** (made by `service.apply.apply_service` on every install and migrate, with the coverage fields above):

| Where | Field | Is |
| --- | --- | --- |
| Issue, after `issue_type` | `serial_no` (Link Serial No), `item_code` (Link Item, read-only: the unit's product), `conversation_url` (Data, URL) | The unit the customer reports on, and the link to the chat or call the case came from (see "Service: the case screen") |
| Issue, after `resolution_details` | `resolution_type` (Link Resolution Type) | How a case solved with "Solved remotely" was solved (see "Service: the case path") |
| Warranty Claim, after `customer` | `issue` (Link Issue), `sales_order` (Link Sales Order) | The report this claim serves, and the order that bills it (a saved Sales Order made from the claim fills it; see "Service: parts and billing"). Neither is needed: a claim can start without an Issue |
| Warranty Claim, after `amc_expiry_date` | `parts_covered`, `labor_covered` (Check) | What the unit's coverage says. A person may untick them; ticking one the coverage does not cover needs the override (see "Service: the warranty gate") |
| Warranty Claim, after those, section "Coverage Override" (permlevel 1) | `coverage_override` (Check), `override_reason` (Small Text, needed when ticked), `override_by` (Link User, read-only), `override_on` (Datetime, read-only) | The approver's override of the coverage (see "Service: the warranty gate") |
| Warranty Claim, after those | `parts` (Table of **Warranty Claim Part**, labelled "Items") | The items to add to the unit or take out of it. A company that calls them "parts" changes the label with a Translation (Customize Form, Change Label) |

**Warranty Claim Part** (a child table, module Hub ERP), Odoo's repair line:

| Field | Is |
| --- | --- |
| `action` | `Add` (a part for the customer) or `Remove` (the faulty part that comes out). The two do different things in "Service: parts and billing", so this one is a fixed list |
| `item_code`, `item_name`, `qty`, `serial_no` | The part. A quantity must be more than 0 |
| `warehouse` | Where an Added part is taken from, or a Removed part is put |
| `covered` | Given under warranty, so sold at rate 0 and charged to the Company's `warranty_expense_account`. Set per row; a row whose Item is set starts Covered as the unit's coverage covers that Item (its own component, else Parts). Only the coverage or the override lets it be ticked (see "Service: the warranty gate") |
| `override_covered` ("Override Covered") | Read-only, set only by the server. The row was Covered when an approver saved the claim with the Coverage Override (see "Service: the warranty gate") |
| `task` | The visit (a Task) that used or removed the part. It must be a Task of this claim (see "Service: the visit") |
| `sales_order_item`, `stock_entry` | Read-only. Filled when the part is on a Sales Order, or received into stock (see "Service: parts and billing") |
| `delivery_doctype`, `delivery_name` ("Shipped On") | Read-only. The Delivery Note, or Sales Invoice that updates stock, that shipped the last of an `Add` part (see "Service: parts and billing") |
| `sent_out_doctype`, `sent_out_name` ("Sent Out On") | Read-only. The Stock Entry that scraps a `Remove` part, or the Purchase Receipt return that sends it back to the supplier (see "Service: parts and billing") |

**What happens**

- **Coverage on the forms.** An Issue or a Warranty Claim with a `serial_no` shows the coverage view at the top (see "Warranty
  components"), from `coverage.resolve`; the claim folds the list under "See parts". The claim asks for the day of its Issue Date;
  the Issue, for today. It is a whitelisted call, `hub_erp.service.claims.coverage_of(serial_no, on_date)` (`view`, and the sentence
  as `line`), open to a user who may read Issues or Warranty Claims (Support Team and Maintenance User have no right on Serial No in
  ERPNext).
- **Parts Covered and Labor Covered.** A claim that is **new**, or whose `serial_no` **changes**, takes the answer of the
  coverage on its Issue Date (`claims.fill_coverage`, a `before_validate` hook of Warranty Claim). The form shows the same answer as
  soon as the unit is typed, and keeps the two checks read-only until the claim is first saved and while its `serial_no` has an
  unsaved change. After that a person can untick them, and every later save keeps what the person set. To mark a covered unit as
  not covered, save the claim and then untick the check. Ticking a check the coverage does not cover needs the override (see
  "Service: the warranty gate").
- **Warranty Claim button.** Create > **Warranty Claim** on a saved Issue that is not Closed (`claims.make_warranty_claim`, like
  ERPNext's "Task" button). It opens a claim with the Issue's customer, unit, company, text (`description`, else `subject`) and sender,
  and keeps the `issue` link. The claim is not saved until the person
  saves it. The Issue's **Connections** list the claims made from it.
- **SLA.** The first install of the service side turns on ERPNext's **Track Service Level Agreement** in Support Settings,
  together with the Warranty Starts On default (while nobody has saved that one). A site that already had the service side gets the
  switch once on its next migrate, from the patch `hub_erp.service.patches.turn_on_sla_tracking` (`patches.txt`). After that the
  switch stays as the user leaves it. A Service Level Agreement is data a company makes: ERPNext lets one apply to Issue and to Warranty Claim.
- **The AI agent** opens the claim as a draft: it starts in the review Workflow state **Proposed**, and a person
  moves it on (see "Agent access"). A claim a person makes starts Open. Its parts rows go with it.
- A Warranty Claim is not submittable in ERPNext, and still is not. Its `status` is ERPNext's own.

## Service: the warranty gate

A part or labor is free under the warranty only when the unit's coverage covers it, or when an approver says so with a reason
(`service/warranty_gate.py`). It is the common pattern of service systems: the coverage decides, a "not covered" line is charged,
and a manager's goodwill is a separate, recorded decision. The case itself is never blocked: a line that is not covered is a paid line.

- **The claim** (`check_claim`, a `validate` hook of Warranty Claim). An `Add` line ticked **Covered** must be covered by the unit's
  coverage on the claim's Issue Date: by its Item's own Warranty Component when the coverage names it (see "The parts of a
  component"), else by the default Parts component. **Parts Covered** needs the default Parts component, and **Labor Covered** the default Labor component. Else the
  save is refused with the reason, for example "Row 1: P-MOTOR is Covered. Motor coverage of SN-123 ended on 01-03-2026. Ask a
  Maintenance Manager to override." A claim with no Serial No covers nothing. A line is checked when it is new or its Item, Action or
  Covered changes, and every line when the claim's unit, Issue Date or override changes; a save that changes none of them (a delivery that
  closes the claim) is not stopped by coverage that ended later. Unticking is always allowed.
- **The override.** Support Settings, section "Warranty and Service", has **Warranty Approver Role** (`warranty_approver_role`,
  Link Role; empty: Maintenance Manager, ERPNext's own role for Warranty Claims and visits, which has no right on manufacturing). That
  role ticks **Coverage Override** on the claim, gives the **Override Reason**, ticks the lines to give free and saves. The override
  covers the lines that are Covered when the approver saves: the server ticks their **Override Covered** (Warranty Claim Part,
  read-only, set only by the server), and it covers Parts Covered and Labor Covered when they are ticked then. A line another person
  adds or ticks Covered later, or whose Item changes or Qty goes up, and a Parts Covered or Labor Covered another person ticks later,
  are checked against the coverage as above (a lower Qty keeps the override). When another person changes the claim's unit or Issue
  Date, no Override Covered holds: every Covered line, Parts Covered and Labor Covered are checked against the new coverage. The
  approver covers them by saving the claim again. The server writes **Override By** and **Override
  On**, and a Comment on the claim and on its Issue: "Covered by override: <reason> - <user>". Unticking the override clears the four
  fields and every Override Covered, and every Covered line is checked again. The fields are at permlevel 1:
  the approver role reads and writes them, and Maintenance User and the AI agent's role (`Hub Agent`) read them
  (`service/override_rights.py`). Each right is given once per role on install or migrate, and a new approver role gets its rights
  when Support Settings is saved; a right a company takes away in Role Permissions Manager stays away. The gate also asks for the role
  in the setting, so a role that was approver before can no longer change the override. Track Changes keeps every change.
- **The order** (`check_order`, a `validate` hook of Sales Order). A line **Given Under Warranty** must come from a claim line that is
  Covered and allowed (by the coverage on the claim's Issue Date, or Override Covered on a claim with the override), or be an RMA
  replacement whose old unit's parts are covered on the order's date. The RMA's **Make Replacement Order** writes the RMA line on each
  order line (Sales Order Item `rma_item`, hidden) and makes a line free by the same rule (`replacement_covered`). An order made
  before `rma_item` was is found from the RMA side (the RMA Item whose `sales_order_item` is the order line), so it needs no change. An RMA has no override. A free line from
  neither is refused.
- **Who approves.** The Role Profile **Service Manager** is the Service Agent's four roles and Maintenance Manager (see "Service: the
  front door"). Service Agent and Technician do not change. A company that wants another approver role names it in Support Settings.
- What the override does not do: it does not tick the lines, and it does not cover lines added after the approver's save. The
  approver ticks each line to give free. Payment for the lines that
  are charged is not part of this.

## Service: installed base

A customer's installed base is the units they own, and a unit's service history is everything that happened to it. Both are
built on the **Serial No** and read what ERPNext and this app already keep; no new DocType.

**Where and when a unit was installed.** ERPNext's **Installation Note** (made from a Delivery Note) records the day and the
address a unit was set up, and nothing reads it back. On submit, each unit in the note gets `installed_at` (the note's
address, if it has one), `installation_date` and `installation_note` on its Serial No (`service/installation.py`; the
fields are in "Service: warranty coverage" above). They are plain fields: a company that does not use Installation Notes can
type them.

- A unit installed again keeps the **later** date: a note older than the unit's record does not replace it.
- **Cancelling** the note puts back the unit's latest other submitted Installation Note for its customer, by the same rule
  (a note with no address leaves the address as it is), and clears the fields when there is none.
- A unit that **leaves the customer the note was for** loses the record: a Stock Ledger Entry of the unit (the same hook that
  restamps the coverage, `service/stock.py`) clears it when the unit is back in a warehouse or its `customer` is no longer
  the note's customer, so a unit returned to stock, or delivered to another customer, is not shown as installed at the old
  address. A unit sent in for repair without a stock movement (the RMA) keeps it.
- A record typed by hand has no `installation_note`, and nothing clears it.

**Installed Base** (Script Report, module `Hub ERP`, on Serial No). Choose a **Customer** (and, if you like, an **Item**): one row
per unit that names the customer, with Item, `Installed At`, `Installation Date`, `Warranty Status` (the Serial No's
`maintenance_status`) and `Parts Covered Until` and `Labor Covered Until` (`coverage.resolve_many`, the same rule as
`resolve`).

**Service History** (Script Report, module `Hub ERP`, on Serial No). Choose a **Serial No**: a line about the unit and its
coverage today, then its events, newest day first:

| Event | Is from |
| --- | --- |
| Stock In, Stock Out | Each stock movement of the unit (the voucher is the Document: a Purchase Receipt, a Delivery Note, a Stock Entry, a return) |
| Coverage | Each submitted or voided Warranty Coverage, on its start date, with the end date of parts, labor and each other component it names, or lifetime |
| Installed | The unit's installation record, linked to its Installation Note |
| Issue | Each Issue that names the unit in its `serial_no` (see "Service: intake and order") |
| RMA | Each RMA that was not cancelled with a line for the unit, on its posting date: the line's RMA Type when the unit came back, "Replaces SN-1" when the unit went out to replace SN-1 (see "Service: RMA") |
| Warranty Claim | Each Warranty Claim of the unit that was not cancelled |
| Visit | Each visit (a Task) of the unit that was not cancelled, on the day it was done (else the day it was planned, else the day it was made), with its Completion Status and the work done (see "Service: the visit") |
| Maintenance Visit | Each Maintenance Visit that names the unit in one of its purposes, with the work done |

A user sees only the events of documents they may read: a source whose
DocType they cannot read gives nothing.

**Adding events (the hook `hub_erp_service_history`).** Each source is a function in a `hooks.py` that takes the Serial No and
returns a list of `HistoryEvent` (`hub_erp.service.types.history_event`: `when`, `kind`, and optionally `doctype`, `name`,
`status`, `detail`). hub_erp lists its own sources under the same key (`service/history_sources.py`), so a company app adds
a function and one line:

```python
hub_erp_service_history = ["acme_custom.history.shipments"]


# acme_custom/history.py
from hub_erp.service.types.history_event import HistoryEvent


def shipments(serial_no):
	rows = frappe.get_list(
		"Acme Shipment", filters={"serial_no": serial_no}, fields=["name", "ship_date", "status"]
	)
	return [
		HistoryEvent(when=r.ship_date, kind="Shipment", doctype="Acme Shipment", name=r.name, status=r.status)
		for r in rows
	]
```

Read with `frappe.get_list` (and check `frappe.has_permission` first) so the user's rights apply. List events oldest first
within a source. The report sorts by day, newest first; on one day the source that comes later in the hook list is shown
first, so a source that adds a step of the unit's life goes where that step falls (stock, coverage, installation, issues,
claims, visits).

**Checking it on a site.** `service/__tests__/test_live_installed_base.py` receives and delivers serial units, installs them,
returns one, and reads both reports: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_installed_base`.

## Service: the visit

The third part of the service side. A technician's trip to a unit is ERPNext's **Task**, not a Maintenance Visit: a Task has
a calendar, an Assign To, a Timesheet and a status, so a repair and a planned service use one calendar and one time path.
ERPNext's own "Maintenance Visit" buttons stay. No ERPNext field is hidden or changed.

**Custom fields** (made by `service.apply.apply_service` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Support Settings, section "Warranty and Service" | `field_service_project` (Link Project) | The Project a new visit goes under. Empty (the default): the visit has no Project |
| Task, section "Service Visit", in the Details tab after `is_milestone` (ERPNext puts a tab break right after `description`, so a field placed there fell in Dependencies) | `warranty_claim` (Link Warranty Claim) | The order this visit serves |
| | `make_claim` (Check, hidden) | Set on a visit opened by **Book visit** on an Issue with no claim: its first save makes the claim (`visits.claim_on_insert`) and clears it |
| | `maintenance_schedule_detail` (Link, read-only) | The planned visit of a Maintenance Schedule this Task serves |
| | `customer`, `service_address`, `territory` | Where the visit is. Fetched from the claim when empty, so a person can change them. `territory` is for an Assignment Rule that sends the visit to a technician |
| | `serial_no`, `item_code` | The unit (fetched from the claim when empty) and its product (read-only) |
| Task, section "Visit Result" | `completion_status` (Partially Completed or Fully Completed), `work_done`, `signed_by`, `customer_signature` | How the visit ended. `completion_status` is needed when a visit of a claim or of a schedule row is Completed |

The visit's window is the Task's own `exp_start_date` and `exp_end_date`; its time is the Timesheets on the Task.

**Make a visit**

- **Warranty Claim**: the button **Book visit** on a saved claim that is not Closed or Cancelled (`visits.make_task`; the server refuses a Cancelled claim). It opens a Task with
  the claim's customer, address, unit, territory, Issue and complaint, under `field_service_project`. A claim that has no address or territory (the one made from an Issue has neither) gives the visit the customer's primary address and territory (`visits.customer_place`); a claim's own value wins. ERPNext's own **Maintenance Visit** button stays under Create, and the Issue's Create > Task is ERPNext's own. The Issue has a **Book visit** too: it opens the visit of the Issue's open claim. When the Issue has none, the visit is made from the Issue and its claim is made only when the visit is saved, in the same save, since a visit serves a claim; a visit closed without saving leaves nothing (`visits.make_task_of_issue`, `visits.claim_on_insert`; see "Service: the case path"). A claim can have many visits.
  The claim's **Connections** list them. A part row's `task` can name only a visit of this claim.
- **Maintenance Schedule**: Create > **Task** on a submitted schedule that still has a Pending row asks which row, then opens a
  planned visit for it (`visits.make_task_from_schedule`), dated on the row's scheduled date. A row has one open Task at a time,
  and a row that is done makes none. A row for more than one unit makes a Task with no unit.
- Neither Task is saved until a person saves it. The AI agent can make one the same way; it starts in the Task's review Workflow
  state **Proposed** (see "Agent access").

**What a saved Task does** (`visits.on_task_update`, a `doc_events` hook; it moves the claim and the row only when status, completion
status or one of the two links changed):

| Task | Warranty Claim |
| --- | --- |
| Working | Work In Progress |
| Completed, Partially Completed | Work In Progress |
| Completed, Fully Completed | Closed, with `resolution_date` (now), `resolved_by` (the Task's Completed By, else the user who saved) and `resolution_details` (the Task's Work Done). The claim's Issue then becomes Resolved when this was its last open claim (see "Service: the case screen") |
| Any other status, Cancelled included | No change |

A claim that was Closed and goes back to Work In Progress loses its three resolution fields. A Cancelled claim is not touched. The
hook writes the claim directly, as ERPNext's visit does, since the person who completes a visit may not edit claims.

For a Maintenance Schedule row, Completed writes the Task's Completion Status and its Completed On date to the row's
`completion_status` and `actual_date`, as ERPNext's Maintenance Visit does. A Task that leaves Completed puts the row back to
Pending. A Task that never completed its row does not touch it, so a Maintenance Visit's result stays.

A correction of a Completed Task moves no status (`visits.refresh_result`). A new Completed On goes to its row's `actual_date`. A
new Work Done goes to the claim's `resolution_details` only when the claim is Closed and this Task is the one that closed it (the
claim's latest Fully Completed Task, by Completed On), so an older visit never overwrites the closing visit's text.

**The claim cannot be Cancelled while a Task of it is open** (a status other than Completed or Cancelled). A Warranty Claim is not
submittable, so ERPNext's own rule for visits never runs on it; a `validate` hook says the same for Tasks.

**Labor.** A technician logs time on the Task in a Timesheet. A **new** Timesheet row on a claim's Task is billable (`is_billable`)
unless the claim's Labor Covered is set (`visits.default_billable`, a `before_validate` hook of Timesheet). It runs once, when the
row is new: after that save the person's choice stays. A Task with no claim keeps ERPNext's default. "Make Sales Invoice" on the claim adds the
billable rows to the invoice (see "Service: parts and billing").

## Service: dealers

A **dealer** is a Customer that buys units from the company to sell on, kept the way ERPNext keeps any buyer: a **Customer** in the
**dealer group** of Support Settings (section "Dealers", `dealer_group`), or in a group under it. The group also carries what ERPNext
keeps on a Customer Group, such as a default price list. ERPNext's Sales Partner is a commission record and is not used. A dealer that
also repairs is a Supplier of the contractor group, tied to its Customer with ERPNext's Party Link.

**The starting setup** (`service/dealers/seeds.py`): the Customer Group **Dealers** (a group, so a company can add child groups such as
one for each sales channel), under ERPNext's root Customer Group, named in `dealer_group`. It is made once, the first time the setting
has never been saved. A setting the company cleared stays clear, and with none, no Customer is a dealer.

**On the unit** (Serial No custom fields, made by `service.apply.apply_service`):

| Field | Is |
| --- | --- |
| `dealer` (Link Customer, "Sold Through") | The dealer the unit was sold through. It stays when the end customer registers the unit |
| `shipped_on` (Date) | The day the unit left the company. A company that loads shipments from another system fills it too |

**A sale to a dealer** (`service/sales.py`): a Delivery Note, or a Sales Invoice that updates stock, to a dealer makes **no standard
coverage**, since the warranty starts when the end customer buys. It writes the dealer on each unit's `dealer`, and the posting date on
`shipped_on`, each only where the unit has none, whatever the setting `warranty_starts_on` is. A Sales Invoice that moves no stock,
when the setting is Invoice date, writes the dealer alone. Cancelling such a delivery, or a return of it (a Delivery Note return, or
a Sales Invoice return that updates stock), clears `dealer` and `shipped_on` on each unit that still names that dealer; a return
also voids whatever coverage the unit has. Cancelling the return writes the dealer back, with the posting date of the delivery it
returned as `shipped_on`, each only where the unit has none.

**The end customer registers the unit** (the Register a serial dialog): a unit owned by a dealer is taken over by the customer, the
dealer moves to `dealer` when that is empty, and the coverage starts on the day the customer says (see "Service: the pickers of the
case"). The dialog's unit area says "Sold through" and "Shipped on" as soon as the serial is typed, and warns, without refusing, when Bought on is before Shipped on.

**Preferred contractors** are the Customer's section "Preferred Contractors", on every Customer, a dealer or not. A visit uses its
own customer's first when one of that customer's rows holds for the visit's postal code or territory; else it falls back to the
unit's `dealer` (see "Service: contractors").

## Service: contractors

A **contractor** is an outside company sent to repair a unit: a Supplier in the **contractor group** of Support Settings
(or in a group under it). It needs no Desk login. ERPNext's own Supplier keeps everything else: its address, contacts, Price
List and purchase invoices.

**Custom fields** (made by `service.apply.apply_service` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Supplier, section "Contractor", after `image` (shown only for a Supplier of the contractor group, `public/js/supplier.js`) | `postal_code_prefixes` (Small Text) | The area it serves: a visit whose postal code starts with one of these, separated by commas or spaces, is in it. Spaces and case do not count |
| | `contractor_territories` (Table MultiSelect of ERPNext's Territory Item) | The area too: a visit in one of these territories, or in one under it |
| | `contractor_skills` (Table MultiSelect of `Contractor Skill`, a Link Service Skill) | What it can do, such as the models it is certified to repair |
| | `labor_pricing` (Per hour, Flat per visit, Visit fee + per hour) | How it charges. The company picks it for each contractor |
| Task (the visit), after `territory` | `contractor` (Link Supplier) | The contractor that takes the visit. Filled by Book visit; the field offers only the contractor group |
| | `no_contractor_reason` (Small Text) | Why no contractor takes it. Shown while there is no contractor |
| | `dealer` (Link Customer, from the unit's `Serial No.dealer` when empty) | The dealer of the unit. Its preferred contractors rank first when none of the visit's own customer's hold for the visit's area |
| | `assignment_status` (Offered, Accepted, Needs a Person, Booked by a Person; read only) | Where the offers of an assignment rule stand. Blank: no rule offered it, or the visit closed before a contractor took it |
| | `assignment_note` (Small Text, read only) | Why the visit needs a person |
| | `required_skills` (Table of `Required Skill`: a Service Skill and Must have or Nice to have) | The skills a contractor needs for the visit. Its model's skills are added (see "Skills") |
| Support Settings, section "Contractors" | `contractor_group` (Link Supplier Group) | Who the contractors are |
| | `contractor_visit_fee_item`, `contractor_labor_hour_item` (Link Item) | The two service Items whose prices are a contractor's fee for one visit and its rate for one hour |
| | `contractor_estimate_hours` (Float, default 1) | The hours of a visit an estimate counts. The person who books can change it |
| | `contractor_job_email_template` (Link Email Template) | What Book visit sends to the contractor's email (ERPNext's Supplier `email_id`, the email of its primary contact), with the visit's fields. Empty: no email |
| | `contractor_model_skill_importance` (Must have, Nice to have; default Nice to have) | How much a visit needs its model's skills |
| Customer, section "Preferred Contractors", at the end of the form | `preferred_contractors` (Table of `Preferred Contractor`: a contractor, a priority, 1 first, and an optional area of postal code prefixes or a territory) | The contractors this customer wants its visits to go to first. A row with an area holds only for a visit in it |

**The starting setup** (`service/contractors/seeds.py`): the Supplier Group **Contractors** and the non-stock Items **Visit fee**
(Nos) and **Labor hour** (Hour, in the Item Group Services), named in the three settings. Each is made once, the first time its
setting has never been saved, and only once ERPNext's setup has made the root Supplier Group and the Item Group Services. A
setting the company cleared stays clear.

**Labor pricing.** The amounts are not fields of their own. They are the buying prices of the two Items on the contractor's
Price List (the Supplier's `default_price_list`), so the purchase invoice of the visit uses the same prices. An Item Price made
for that supplier wins over one for every supplier, and only a price valid today counts (`pricing.choose_price`). The estimate of
one visit (`pricing.estimate`):

| Labor pricing | Estimate |
| --- | --- |
| Per hour | hours × the Labor hour price |
| Flat per visit | the Visit fee price |
| Visit fee + per hour | the Visit fee price + hours × the Labor hour price |

A pricing that is not set, or an amount it needs that has no price, gives no estimate.

**Skills.** A skill (the DocType `Service Skill`, module Hub ERP) is the company's: a model a contractor is certified to repair
is one kind, a trade or a language is another. A skill with an **Item** (Link Item) is a model skill: a visit of that Item, or of a
variant of that template, needs it. A contractor has skills (Supplier `contractor_skills`). A visit needs skills, each a **Must
have** or a **Nice to have** (Task `required_skills`). A new visit, or one whose model changes, gets its model's skills, with the
importance of Support Settings (`visit_skills.add_model_skills`, Task `validate`); a skill a person took out stays out until the
model changes again. A contractor lacks the must-haves it does not have, and has the nice-to-haves it has (`skills.fit`).

**The Contractor Explorer** (`/app/contractor-explorer`, roles Purchase Manager and User, Projects Manager and User, Support
Team and System Manager; in the Quality sidebar, see "Where the screens are"). Desk's page head holds the filters: Postal Code,
Territory, Item (its skills count), Must Have Skill, Customer (any Customer; its preferred contractors first; Book visit opens it with the visit's own customer when
one of that customer's preferred contractors holds for the visit's area, else the visit's dealer), Labor Pricing, Hours, "Only those who serve the area", and
Assignment Rule (rank by that rule's steps). Under them is the same Vue grid as the Item
Explorer (`public/js/contractor_explorer.bundle.js`, `public/js/contractor_explorer/`, and the shared `public/js/explorer_grid/`):
filter boxes under the text headings, a sort on Contractor, Visit Fee, Per Hour and Estimate, and rows loaded as the user
scrolls. The rows are ranked by the steps of an assignment rule (`ranking.rank`, see "Assignment rules"): the rule picked, else
the rule of the visit Book visit picks for, else every step on and none leaving anyone out: the preferred contractors (of the Customer filter)
first, by their priority ("#1"), then those who serve the area, then those with every must-have skill, then those with
more of the nice-to-have skills, then by the estimate (none last), then by name. A contractor the rule's steps leave out comes
last, with why ("Left Out By the Rule"). The skills counted are the model's,
the Must Have Skill, and in Book visit the visit's Required Skills; "Has the Skills" marks a contractor with every must-have,
and "Lacks" names the must-haves it does not have. A contractor serves the area when the postal code starts with one of its prefixes
(the longest is shown, "serves 787"), or the territory is one of its territories or under one (the nearest is shown). A link
fills the filters: `/app/contractor-explorer?postal_code=78704&item_code=<model>`.

**Book visit.** A visit (a Task of a Warranty Claim or a Maintenance Schedule row) that is not Completed or Cancelled has a
**Book visit** button (`public/js/task.js`). It saves the visit if needed, then opens the Contractor Explorer in a dialog, with
the postal code of the visit's Service Address, its territory and its model as the filters, and the visit itself, whose Required
Skills the ranking reads (`api.picker_filters`). Each row has
a round button; the pick shows in the Picked tray's sheet with its pricing and estimate. **Book visit** writes the contractor on the
visit and, when the contractor has an email (ERPNext's Supplier Email Id, from its primary contact) and Support Settings names a template, emails it the visit; the
email is kept on the visit's timeline. A site with no outgoing Email Account still books the visit, and an orange note says the job was not emailed. **No contractor can take it** asks why and writes the reason instead, clearing the
contractor (`api.book_visit`).

**The calls** (`service/contractors/api.py`). `find_contractors(filters, start, page_length, sort_by, sort_order)` and
`get_columns()` let in a user who may read Suppliers or may edit Tasks: the person who books a visit has Projects User, not a
buying role. `book_visit(task, contractor | no_contractor_reason)` needs write on the visit and refuses a Supplier outside the
contractor group or a disabled one. `picker_filters(task)` needs read on the visit. `contractor_group()` and
`is_contractor_group(group)` answer any Desk user: the forms that need them are opened by people who may not read Support
Settings.

**Assignment rules.** A **Contractor Assignment Rule** (`/app/contractor-assignment-rule`, in the Quality sidebar's Setup;
roles System Manager, Projects Manager and Purchase Manager, Support Team reads) says how the contractors of a visit are
ranked and whether the visit is offered by itself. It has the shape of Frappe's Assignment Rule (what it applies to, a
priority, Enabled), but its conditions are fields, not code, and it assigns Suppliers, not Users (`assignment_rule.py`):

| Part | Fields |
| --- | --- |
| Applies to | `document_type` (Task), `enabled`, `priority`: a visit takes the enabled rule of the highest priority whose conditions it meets; two of the same priority go by name |
| Conditions (blank: every visit) | `brand` (of the visit's model, or of its template), `item_group` (the model is in it or under it), `territory` (the visit is in it or under it), `needs_dealer` |
| Ranking, each step on or off, in this order | `use_preferred` (the preferred contractors of the visit's customer, else of its dealer, first; `rules.preferred_party`); `use_area`, with `area_required` (leave out those outside the area, but not a preferred one) and `postal_prefix_length` (only that many characters of the visit's postal code are compared; 0: all); `use_skills`, with `must_have_required` (leave out those who lack a must-have); `use_price` (the lower estimate first), with `max_estimate` (leave out an estimate above it; 0: no limit) |
| Offer the job by itself | `auto_assign`; `offer_preferred` (to a preferred contractor), `offer_others` (to the others), `offer_skill` (the others only with this skill); `reply_days` (default 2); `after_limit` (Next contractor, the default, or A person); `max_offers` (default 3) |

**Offers** (`offers.py`, `offer_flow.py`). When a visit (a Task of a claim or a schedule row) with no contractor and no
Contractor Assignment is saved and its rule offers by itself, a background job after the save offers it to the best-ranked
contractor the rule may offer it to. The offer is a **Contractor Offer** (the job as a reference, the contractor, its
`contractor_email` from the Supplier's own Email Id (of its primary contact), the rule, Offered, Accepted, Declined, Expired or Withdrawn,
sent on, reply by), and the visit's Contractor Assignment is Offered. The offer record is the channel; this code sends no
email. The visit's Connections list its offers, and so does the Contractor Offer list (in the Quality sidebar).

The contractor answers in one of two ways, both through the same answer (`offers.answer`), with the same checks: the offer
must still be Offered and before its reply time.

- Staff who hear the answer by phone press **Accept** or **Decline** on the Contractor Offer form (`answer_by_staff`; needs
  write on the visit).
- The contractor opens a signed link (see "The links"). The Notification **New contractor offer** (document Contractor
  Offer, event New, channel Email, to `contractor_email`) emails the visit's subject, the reply time and both links, from
  the Jinja method `contractor_offer_links(doc)` (`hooks.py` `jinja`). It is made once, turned off
  (`offer_notification.py`); a company turns it on, and changes its text, in the Notification list.

Then:

- **Accept** writes the contractor on the visit; its Contractor Assignment is Accepted.
- **Decline** sends the visit to the next contractor at once.
- No reply by the reply time: the hourly job (`expire_offers`) makes the offer Expired, and the visit goes to the next
  contractor, or, when the rule says "A person", onto the Needs a Person list.
- After the rule's most offers, or when no contractor is left that the rule may offer it to, the visit goes onto the **Needs a
  Person** list: its Contractor Assignment is Needs a Person, with why in its Assignment Note. The Service Desk shortcut
  "Visits that need a person" counts and opens them. A person books it with Book visit.
- Book visit by a person (a contractor, or "No contractor can take it") withdraws an open offer, and the visit's Contractor
  Assignment is Booked by a Person, so no rule offers it again.
- A visit saved with a contractor, or as Completed or Cancelled, another way (on its form) withdraws its open offers, with
  why in the offer's note (Task `on_update`). An Offered or Needs a Person visit leaves those lists: with a contractor its
  Contractor Assignment is Booked by a Person, and finished with none it is blank, with why in its Assignment Note. An answer to an offer whose visit already has a contractor or is finished
  changes nothing on the visit and withdraws the offer; the link or the button says the offer is closed.
- A Withdrawn offer was not the contractor saying no. It does not count toward the rule's most offers, and its contractor
  may be offered the visit again. A finished visit that is opened again (blank Contractor Assignment) goes on with its
  offers: its Declined and Expired offers still count toward the most offers and their contractors are not offered it
  again, so it may go straight back to the Needs a Person list.

Each step writes a comment on the visit's timeline.

**The links** (`offer_link.py`, `offer_pages.py`). A link is `/contractor-offer?offer=...&action=accept|decline&exp=...&_signature=...`
(a `website_redirects` rule sends it to `offer_pages.open_offer`). The signature is Frappe's `get_signed_params`, an HMAC with
the site's secret over the offer, the action and the expiry, which is the reply time (the offer's `link_expires`); nothing
else is stored. Opening a link
signs no one in and changes nothing: it shows the job (its subject, model, postal code and reply time, not the customer)
and a button that posts the answer (`answer_offer`), so a mail scanner that opens links cannot answer. A link works once,
while its offer is Offered and before its reply time; a used, expired or closed link, or one changed in any part, says so and
changes nothing. These links serve until there is a contractor portal.

A map of the contractors is not part of this; it would need map points for the addresses.

## Service: parts and billing

The fourth part of the service side: a claim's parts and time become ERPNext's own documents. No new DocType, and no ERPNext
field is hidden or changed. Every button opens or makes a **draft**: a person has the final say by submitting it (the AI agent may
press the buttons too; it cannot submit).

**Custom fields** (made by `service.apply.apply_service` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Support Settings, section "Warranty and Service", after `rma_receipt_stock_entry_type` | `defective_parts_warehouse` (Link Warehouse) | Where "Receive removed parts" puts a faulty part, when its row names no warehouse |
| | `removed_parts_stock_entry_type` (Link Stock Entry Type) | What takes a removed part in. Empty: Material Receipt |
| | `labor_item` (Link Item, not a stock Item) | The service Item of the labor line on the invoice |
| Quotation, Sales Order, Sales Invoice, after `customer_name` | `warranty_claim` (Link Warranty Claim, read-only) | The claim the document bills. ERPNext's mapper copies it from a Quotation to its Sales Order and from a Sales Order to its Sales Invoice |
| Quotation Item, Sales Order Item, Delivery Note Item, Sales Invoice Item, after `item_name` | `warranty_claim_part` (hidden), `given_under_warranty` (Check, read-only) | The part row of the claim the line came from, and whether the line is free under the warranty. Both copy down the same chain |
| Warranty Claim, after `parts` | `billing_summary` (HTML) | The line the form fills under the parts |

The Company's `warranty_expense_account` (see "Service: warranty coverage") is where the cost of free parts goes.

**The buttons** (a saved Warranty Claim that is not Cancelled; each shows only when it has work to do; **Make Sales Order** is a button of the top bar, since it is a next step of the case, and the others are under Create):

| Button | Makes |
| --- | --- |
| **Make Quotation** | A Quotation, not saved, with a line for each `Add` part that is on no live Quotation or Sales Order. ERPNext prices it (`set_missing_values`). A covered part is a free line: rate 0, 100% discount, `given_under_warranty`. Customer approval first: the Quotation's own Create > Sales Order carries its lines |
| **Make Sales Order** | The same lines on a Sales Order, not saved. A button of the top bar (see "Service: the case path") |
| **Make Sales Invoice** | A Sales Invoice, not saved. It bills what the claim's submitted Sales Orders still have unbilled (ERPNext's own Sales Order to Sales Invoice, so a line billed after a Delivery Note is billed as ERPNext does), and adds the **billable, unbilled time of the submitted Timesheets on the claim's visits**: each row in the invoice's own `timesheets` table, and one line of the Labor Item (hours, and their average rate). ERPNext marks the Timesheets Billed when the invoice is submitted. A claim with no Sales Order and no time has nothing to bill; with time and no Labor Item, the button says to set it |
| **Receive removed parts** | One draft Stock Entry (type `removed_parts_stock_entry_type`, else Material Receipt) that takes each `Remove` part that is not in stock yet into the row's warehouse, else the Defective Parts Warehouse, at zero value (`allow_zero_valuation_rate`). Its name goes on each row's `stock_entry`. Cancelling or deleting the entry clears it, so the part can be received again. A Remove part must be a stock Item |
| **Scrap removed parts** | The next step for a removed part in stock (its `stock_entry` is submitted, and no live scrap or supplier return has it). One draft Material Issue Stock Entry that takes each such part out of the row's warehouse, else the Defective Parts Warehouse. Its name goes on each row's "Sent Out On" |
| **Return removed parts to supplier** | The other next step, for the same parts. It asks for the Supplier and, if you like, the supplier's own RMA number (`supplier_rma_no`). One draft Purchase Receipt return (`is_return`, against no receipt: the faulty part came out of a customer's unit, not off a purchase) of each part from that warehouse, at zero value, as it is in stock. Its name goes on each row's "Sent Out On". A credit from the supplier is a Debit Note a person makes on the supplier's invoice |

A part row is on **at most one live document**: a part that is on a draft or submitted Sales Order, or on a Quotation that is not Lost
or Expired, is left out of the next Quotation or Sales Order, and when every part is held the button says which documents hold
them. Add another part and the button takes only that one. Time is billed once: a Timesheet row that an invoice billed is not billed
again. A cover of **labor** is not a line: covered labor is not billable (`visits.default_billable`), so it is never invoiced.

**What a saved Sales Order tells the claim** (`billing.on_order_update`, a `doc_events` hook): the claim's `sales_order` (the newest live
order, unless the one it names is live) and each part row's `sales_order_item`. Cancelling or deleting the order puts them back.

**What a shipment tells the part row** (`billing.on_shipment_submit`, an `on_submit` hook of Delivery Note and Sales Invoice): a
submitted Delivery Note, or Sales Invoice that updates stock, whose line came from a part row writes itself on the row's "Shipped
On" once the row's Sales Order line is all delivered (ERPNext's own `delivered_qty`), so a part sent in two parcels counts as
shipped with the second. A return, and an invoice that moves no stock, ship nothing. Cancelling a shipment takes the mark off a row
whose line is no longer all delivered (`billing.on_shipment_gone`).

**What a scrap or a supplier return tells the part row** (`billing.on_sent_out_gone`, an `on_cancel` and `on_trash` hook of Stock
Entry and Purchase Receipt): cancelling or deleting the document that sent a removed part out clears the row's "Sent Out On", so the
two buttons offer the part again.

**A parts-only claim closes itself** (`billing.close_when_parts_done`, run by the same hook, and by any Sales Invoice of a claim's parts):
a claim that is Open or Work In Progress, has no open visit (a Task not Completed or Cancelled) and has at least one `Add` part,
becomes **Closed** when every `Add` part is shipped, or, for an Item that is not a stock Item and so never ships, is on a submitted
Sales Invoice that is not a return. It is saved as a person would close it in its form (with the system's rights), with
`resolved_by` the user who submitted the shipment and a `resolution_details` that names it, so its Issue resolves (see "Service:
the case screen"). A claim with an open visit waits: the visit closes it. `Remove` parts do not hold the claim open.
Cancelling the shipment opens such a claim again (`billing.reopen_when_parts_undone`, run by `billing.on_shipment_gone`): a
**Closed** claim with no Fully Completed visit whose `Add` parts are no longer all done becomes **Open**, with its resolution cleared,
saved the same way, and its Issue, when **Resolved**, is **Open** again with a note that names the cancelled document
(`claims.reopen_issue`). A claim that a Fully Completed visit closed stays Closed.

**Where the cost of a free line goes.** A Delivery Note or Sales Invoice line that is `given_under_warranty` with rate 0 gets the Company's
`warranty_expense_account` as its `expense_account` (`billing.set_warranty_expense_account`, a `validate` hook). The Delivery Note
then posts the parts' stock cost to that account, not to cost of goods sold. A Company with no such account keeps the default, and a
message says so. A free replacement line of an RMA is marked the same way (see "Service: RMA"). A line whose rate someone raised above 0 is not free: it keeps
the default account.

**The totals line** under the parts (`billing.billing_summary`, a whitelisted call the form makes) shows, in the company's currency:
*Warranty cost (covered parts)*: the quantity of each covered `Add` part times its stock cost (the valuation rate of the warehouse that has most of it, else the
Item's valuation rate or last purchase rate); *Customer pays*: the uncovered `Add` parts at the price the Sales Order would give, plus the
billable time of the claim's submitted Timesheets (parts and labor are shown apart). It counts all the claim's parts and time, billed or not.

**Taking payment before shipping.** A claim's order has free lines and paid lines, and its Grand Total counts only the paid
ones. When the customer must pay first, staff use ERPNext's own Payment Request; Hub Core adds no button for it:

1. On the submitted Sales Order, **Create > Payment Request**. ERPNext opens the request for what is still due (the Rounded
   Total, else the Grand Total, less the advance paid), to the order's contact email, through the Company's default Payment
   Gateway Account. Check it: the draft is the preview.
2. **Submit** it. ERPNext emails the pay link.
3. The customer pays on the gateway's page, signed in or not (see "Paying on Frappe 16" under "Shop"). The request becomes
   Paid, ERPNext makes a Payment Entry against the order (an advance), and the order's **Advance Payment Status** becomes
   **Fully Paid**.
4. Ship it ("Ship items"). A customer with Payment Terms ships first and pays the invoice.

Advance Payment Status counts Payment Requests only: a Payment Entry made by hand against the order (a card taken by phone)
counts as an advance, and leaves the status as it was. To send the email again, use **Resend Payment Email** on the request.

**Set up the gateway** (once, in ERPNext; Hub Core holds no gateway keys). For PayPal:

1. **Outgoing email**: an Email Account with "Enable Outgoing" and "Default Outgoing" on. The pay link goes out by email.
2. **PayPal Settings**: API Username, API Password and Signature ("Use Sandbox" to try it first). Saving it makes the
   Payment Gateway "PayPal".
3. **Payment Gateway Account**: Payment Gateway "PayPal", the Company, the Payment Account (the bank or cash account the money
   goes to, in the order's currency), Payment Channel "Email", and **Is Default** on. Its "Default Payment Request Message" is
   the email's text.
4. **Rights**: Create > Payment Request shows to a user who may create a Payment Request. Accounts User may; for the people
   who take the calls, give their role Read, Write, Create and Submit on Payment Request in the Role Permission Manager.

**Good to know.** A part with no price in the price list is a line at rate 0 for the person to fill in, as ERPNext does. The Warranty Claim form starts a part
row Covered as the unit's coverage covers its Item; the server does not guess, so a row made through the API is covered only when it says so, and the
warranty gate refuses one the coverage does not cover (see "Service: the warranty gate").

## Service: the pickers of the case

The two hard choices of a call, made inside the forms: which unit the customer means, and which items to send. Both are Desk
dialogs on the Issue form and the Warranty Claim form; no ERPNext field or button is changed. The words are generic: a "serial" is
a Serial No, an "item" is an Item. A company that says "machine" or "part" renames the labels with a Translation (Customize Form,
Change Label), which is data and not code.

**Pick a serial** (`public/js/serial_picker.js`, a button of the Issue form that is not Closed, also while the Issue is new). The
dialog lists the customer's registered serials, each with the model and its coverage pills, and
a **Pick** button; the serial of the case says **This case**. The list is `hub_erp.service.customer_summary.get`, so there is no new
call. The customer can be changed in the dialog; a pick puts the serial, and the customer when the case had none, on the form (the
form's own handler then shows the coverage). The dialog's button **Register a serial** opens the Register dialog.

**Register a serial** (`public/js/register_serial.js`, `service/registration.py`). The customer's unit is made in one step: the Serial No
and a Warranty Coverage from the day it was bought. Customer, Serial No, Item (a registrable Item, see below) and Bought on are asked,
and Use when the Item's terms name two uses or more (`registration.uses_of`). Between Item and Use, the unit area holds what is known of the
serial as soon as it is typed, before a Use is picked (`show_unit` with `registration.unit_notes`: label and value lines and
yellow warnings, see "Warranty components"; it asks again when Bought on changes). Under the form, the coverage view says what the coverage will be (`registration.preview`: the Item's terms for that use
counted from that day, component by component, by the same rule as every screen, and the company's start-date hook when the serial
is typed); it waits for the Use when one is asked. A Serial No field a company added and marked
Mandatory, or "Allow in Quick Entry" in Customize Form, is in the dialog too (`registration.extra_fields`); `register_serial` takes
no value for any other field.

- When the typed serial exists, the dialog fills the Model by itself (`registration.item_of_serial`). A serial new to ERPNext needs
  the Model picked. When the serial changes to a new one, a Model the dialog filled is cleared; a Model the person picked is kept.

- The Item list is `registration.registrable_items`, and a new serial's Item is checked again on the server with the same rule
  (`rule.is_registrable`). An Item is registrable when it is enabled, is not a template (`has_variants`) and is not a warranty plan,
  and it either gives a warranty (a Warranty Terms row gives days or lifetime, or the Item's `warranty_period` or
  `warranty_labor_period` gives days) or has Has Serial No on. A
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
  the Service Agent's roles have (see "What Support Team lacks in ERPNext").
- **Proof of purchase** is an optional Attach field. `register_serial` takes the file URL (`proof_of_purchase`) and points the File at the
  Warranty Coverage it made (`attached_to_doctype`, `attached_to_name`) with `document_type` "Proof of purchase" (see "Typed
  attachments"; when staff deleted or renamed that kind the File is attached with no kind); when the model gives no coverage the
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
  Component, else the default Parts (`warranty_gate.covered_items`), on the Issue Date of the Issue's open claim, or today when it has none.
  A quote needs the right to read a Warranty Claim.
- **Create claim and order** (`send_items.send(issue, items)`) makes the Issue's Warranty Claim with the picked items (the Issue's open
  claim takes them when there is one) and a draft Sales Order for the claim's items that no live order holds
  (`billing.make_sales_order`), in one transaction. Nothing is submitted: the form opens on the order, and a person submits it. Shipping
  stays the warehouse's Delivery Note (see "Service: parts and billing"). A Closed Issue, an Issue with no customer and an item with a
  quantity of 0 or less are refused.
- A quote saves nothing.

**Pick items** on a Warranty Claim: the Items table has the same dialog with the button **Add to Items**. The picks go into the table
through `hub_erp.item_explorer.add_to_table` (`uom_field: null`: the table has no UOM), each row starting Covered as the unit's coverage on
the claim's Issue Date covers its Item, and the tray prices them the same way. A Closed or Cancelled claim takes none.

Map, Registered-serial list on Customer 360 and the Serial No list, and the Case path bar and the other next-step buttons are not part of
this.

## Service: RMA

The return side of the service side. ERPNext has returns (a Delivery Note or Sales Invoice return, a credit note, a Purchase
Receipt return) but no object that says *this customer may send these units back, and this is what happens to each*. The **RMA**
(return merchandise authorization) is that object. It is modelled on OCA's `rma`, ForgeFlow's `rma.order` and Dynamics 365's RMA,
and it adds no stock of its own: every move is an ERPNext document, made as a draft by a button. No ERPNext field is hidden or
changed.

**Three DocTypes** (module Hub ERP):

- **RMA Type** is the company's list of kinds of return, like ERPNext's Stock Entry Type: "Warranty exchange", "30-day refund", "Depot
  repair". The list is data; the one fixed thing is its `outcome` (Refund, Replace, Repair or Return), because the buttons act on it.
  `receive_unit` (on by default, for Refund and Replace) says whether the unit comes back: off, the customer is refunded or replaced
  without sending it in. `receipt_warehouse` is where a company-owned unit goes (empty: the Company's *Default Warehouse for Sales
  Return*). `disabled` stops a type being picked on a new line. **Refund**, **Replace**, **Repair** and **Return** (one per outcome) are made
  once, on install or the first migrate that has them; rename, disable or delete them as you like and they are not made again. **Disable Repair** to turn repair send-ins off: RMA still
  works for the other outcomes.
- **RMA** (submittable, `RMA-.YYYY.-`) has the customer, company, request date, the `issue` that started it, the return-from
  contact and address, the lines, and a read-only `status`. **Submit authorizes the return**: the number goes to the customer. A
  company that wants a second approval adds a Workflow, which is user data. An AI agent can only open a draft.
- **RMA Item** is one unit (or one quantity of a product with no serial numbers): `serial_no`, `item_code`, `qty`, `rma_type`, the sale it came
  from (`against_doctype`, `against_name`, filled from the unit's stock history, and yours to change), and `coverage`, the sentence
  `coverage.resolve` gives for the unit on the request date. From "Progress" on the fields are read-only and filled by the buttons and the
  documents they make: `received_qty`, `received_on`, `receipt_doctype`/`receipt_name`, `credit_note`, `sales_order`, `replacement_serial_no`,
  `delivery_note`, `warranty_claim`, `returned_on`, `supplier_return`. They can change on a submitted RMA; so can `rma_type`, from Repair to Replace or Refund,
  while the claim is open and the unit has not gone back (OCA's `rma_repair` rule).

**Status** follows the lines: *Draft*, then *Authorized* on submit, *Partly Received* while some units are still to come in, *Received*,
*Completed* when every line is done, *Cancelled*. An RMA that becomes Completed or Cancelled resolves its Issue when nothing else of the Issue is
open (see "Service: the case screen"). A line is **done** when its last step is: Refund, the credit note is submitted; Replace,
the replacement was delivered; Repair, the unit went back **and** its claim is Closed; Return, the unit went back. An RMA cannot be cancelled once
a unit has moved or a document is still open: delete or cancel that first.

**The buttons** (under **Actions** on a submitted RMA; they work on the lines picked in the grid, or, with none picked, on every line they fit).
Each makes a **draft** and writes its name on the line, so a person submits it. None submits anything.

| Outcome | Button | Makes | Unit |
| --- | --- | --- | --- |
| Refund | Receive | a sales return of the sale, limited to the line's unit: a Delivery Note return with *Issue Credit Note* on (ERPNext makes the credit note when it is submitted), or, for a sale on a Sales Invoice that updated stock, a Sales Invoice return that updates stock | comes in, becomes the company's |
| Refund, type's `receive_unit` off | Make Credit Note | a Sales Invoice return that does not update stock, against the invoice that billed the sale | stays |
| Replace | Receive | one Stock Entry (type from the Support Settings entry *RMA Receipt Stock Entry Type*, default Material Receipt) that takes the unit into the type's receipt warehouse at **zero value** | comes in, becomes the company's |
| Replace | Make Replacement Order | one Sales Order for the new unit, at **rate 0 when the old unit's parts are covered** on the order's date (`warranty_gate.replacement_covered`), else at the price list's rate. Each line keeps its RMA line (`rma_item`), so the order's warranty gate checks it on every save. Change the Item first if the replacement is another product | goes out |
| Repair | Mark Received, then Make Warranty Claim, then Mark Returned | a Warranty Claim (`rma`, serial, customer, Issue and the coverage answer filled). The other two buttons only record the date | **not put into stock** |
| Return | Mark Received, Mark Returned | nothing | **not put into stock** |
| Refund, Replace (unit in stock) | Return to Supplier | a Purchase Receipt return against the receipt that brought the unit in (the one on its Serial No, or the one you name) with the supplier's own number in `supplier_rma_no` | goes out |

*Why a repair is not put into stock.* The unit stays the customer's, and ERPNext has no owner on stock. Every way in and out damages the Serial
No: a Material Issue marks it Consumed, a zero-rate Delivery Note restarts its warranty. So the RMA line records `received_on` and `returned_on`, an optional
**Shipment** (it has a new `rma` link) tracks the parcel both ways, and the Serial No is never touched: its customer and warranty dates stay. A company that
wants the unit on its shelf receives it at zero value into its own warehouse by hand; the coverage re-stamp (`stock.py`) puts back the dates after each move.

*Mark Received* and *Mark Returned* record a fact with no draft behind them, so the AI agent is refused them: a person says a unit arrived or left.

**What the documents tell the line** (`service/rma/events.py`, `doc_events` of Delivery Note, Sales Invoice, Stock Entry, Purchase Receipt,
Sales Order and Warranty Claim):

- A return Delivery Note, a return Sales Invoice that updates stock, or a Stock Entry that was the line's receipt sets `received_qty` and `received_on` when it is submitted.
- A return Sales Invoice sets `credit_note`: the one a button made, or the one ERPNext made when the return Delivery Note was submitted. A credit note that takes
  no unit back also **voids the unit's coverage**, as a return that takes it back does (`sales.py`; the refund voids the coverage, Q7 of the design).
- A Delivery Note that delivers the order row made for a line (its `so_detail`) sets `returned_on`, `replacement_serial_no` and `delivery_note` and calls `coverage.move`: the new unit **keeps the old unit's end dates**, the
  old coverage is voided with "Replaced under RMA-…". This runs before the sale's own, so the new unit does not also get a second standard coverage; a replacement of a unit that had no
  coverage gets the Item's standard coverage as any delivery does.
- A replacement goes out on a Delivery Note. A Sales Invoice that updates stock is refused when a row delivers a replacement order row
  ("Deliver an RMA replacement on a Delivery Note"), since only the Delivery Note moves the coverage.
- A Warranty Claim saved by anyone works the status out again; a Repair line is done only when its claim is Closed.
- Cancelling or deleting any of these documents makes the line forget it, so its button can make the document again. Cancelling the Delivery Note of a
  replacement voids the coverage the new unit took over and does not give the old unit its coverage back: both units have none for a while. When the order
  row is delivered again, `coverage.move` gives the new unit the end dates of the coverage it voided under "Replaced under RMA-…" (that coverage stays
  voided), and neither the delivery nor an invoice that bills it gives the unit a standard coverage too.

**Make RMA.** *RMA* under **Create** on an Issue, a submitted Delivery Note or Sales Invoice (one line per unit), and a Serial No (`actions.make_rma`). It opens an unsaved
RMA with the customer, company, Issue and the sale of each unit (`lines.sale_of` reads the unit's last outward Delivery Note or Sales Invoice from its Serial and Batch Bundles). The
Issue's **Connections** list its RMAs.

**Custom fields** (made by `service.apply.apply_service` on every install and migrate; a second run changes nothing):

| Where | Field | Is |
| --- | --- | --- |
| Warranty Claim, after `sales_order` | `rma` (Link RMA) | The return a repair claim was made for |
| Shipment, after `shipment_delivery_note` | `rma` (Link RMA) | The return a parcel belongs to |
| Purchase Receipt, after `supplier_delivery_note` | `supplier_rma_no` (Data, shown on a return) | The supplier's own number for a return to them |
| Support Settings, after `warranty_starts_on` | `rma_receipt_stock_entry_type` (Link Stock Entry Type) | What takes a replaced unit in. Empty: Material Receipt |
| Sales Order Item, after `item_name` | `rma_item` (Data, hidden) | The RMA line a replacement line replaces (see "Service: the warranty gate"). It is copied like `given_under_warranty`, so an amended order keeps it |

**Left for the other parts of the service side.** A free replacement line is marked `given_under_warranty` and its rate is 0; the Delivery Note and the Sales Invoice post its cost to the Company's
`warranty_expense_account` (see "Service: parts and billing"). A company app adds its own RMA Types and Workflow states. Permissions: RMA and RMA Type may be read by Stock User, Sales User, Support Team and Maintenance User; RMA may
be created and changed by them (Stock User, Sales User, Maintenance User), and submitted and cancelled by System Manager, Stock Manager, Sales Manager and Support Team.

**Checking it on a site.** `service/rma/__tests__/test_live.py` runs every outcome from request to done with ERPNext's own documents: start a test site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`), then `bench --site erp run-tests --module hub_erp.service.rma.__tests__.test_live`.

## Service: the front door

The first screen of the service side, and what a person types to find a customer. It is data and setup code: no logic
beyond one `validate` hook. `service.desk.apply.apply_service_desk` makes it on every install and migrate; a second run
changes nothing.

**The Service Desk.** A public Workspace, `Service Desk`, with five Number Cards (Open cases, Past SLA, Open claims, Visits
to do, and Agent drafts to review, the claims in Proposed that the AI agent made and no person has taken), nine shortcuts
(Find a customer, Customer 360, New case, Warranty claims, Visit calendar, Installed base, Plans to finish, Visits that need a
person, RMAs) and two quick lists (My open cases, My
visits: the ones assigned to the signed-in user). The roles `Support Team` and `Maintenance User` see it, and it is the
Home Page of the role `Support Team`, so a person with that role lands on it after sign-in, with a password or with
the email link (Frappe sends the link's sign-in to the first app's home; `front_door/sign_in_link.py` sends a desk user
whose role has a home page there instead). Opening `/login` when already signed in still goes to the first app's home.
**Plans to finish** shows how many draft Warranty
Coverages have no unit (a plan sold with no unit, or with more than one; see "Drafts" under "Service: warranty coverage")
and opens that list, so a person adds the unit and submits each one. A site that made the Workspace before it came gets
the shortcut, after Installed base, on its next migrate (`patches/add_plans_to_finish_shortcut.py`). **Visits that need a
person** counts the visits an assignment rule could not give to a contractor by itself (see "Offers" under "Service:
contractors") and opens that list.
It is the Workspace of Quality
Management, not Hub ERP: Frappe opens a Workspace inside the sidebar of its module, and Hub ERP has none, so a Hub ERP
Workspace would open under Accounts. Its Number Cards are of Hub ERP. A row for it sits at the top of the Quality sidebar,
and Issue and Task are rows beside Warranty Claim (see "Where the screens are"). A company with the module map
`hub_erp_module_access` lists Quality Management for the service roles, or they do not see it.

**The Role Profile "Service Agent".** Support Team, Maintenance User, Projects User and Stock User: ERPNext gives Issue,
Warranty Claim, Task and Serial No to four different roles, and a user with only some of them is refused when they make a
claim. The Workspace, its cards and the profile are made once (the site default `hub_erp_service_desk_made`), so a company
that edits or deletes them is not put back. Roles are the company's (ADR 0011).

**The Role Profile "Service Manager".** The Service Agent's four roles and Maintenance Manager, the default Warranty Approver Role
(see "Service: the warranty gate"): the person who may give a line under the warranty that the coverage does not cover. Maintenance
Manager is ERPNext's role for Warranty Claims and visits and gives no right on manufacturing. Made once like the others (the site
default `hub_erp_service_manager_profile_made`); a site that made the other profiles before gets it on its next migrate.

**What Support Team lacks in ERPNext** (`service/desk/rights.py`). The role gets **read** on Support Settings, because ERPNext's Issue form
reads two of its fields as it opens and only System Manager may read it, so every Issue showed "No permission for Support Settings". It
gets **read, write and create** on Serial No, because ERPNext lets only Stock Manager and Item Manager make one, so the person who takes the
call could not register the customer's unit. Each is a Custom DocPerm row, made once (the site default `hub_erp_support_team_rights_made`),
so a company that takes a right away in Role Permissions Manager keeps it taken away. As with the agent's rows, Serial No and Support
Settings then follow their Custom DocPerm rows, not the standard rows an ERPNext update brings.

**A new Issue opens in its full form** (`service/desk/issue_form.py`). ERPNext marks Issue "Quick Entry", and Desk's quick entry asks only
for the Subject, so a case made from a unit or from Customer 360 hid its customer and unit. Quick Entry is turned off with a Property
Setter, as Customize Form does it. A site with its own Property Setter for it is left alone. It is done once (the site default
`hub_erp_issue_full_form_made`), so a company that turns Quick Entry on again in Customize Form keeps it on.

**Connections.** Customer and Serial No get a "Service" group, as Customize Form's Connections tab would add it: on a
Customer, its Serial Nos, RMAs, Tasks and Warranty Coverages; on a Serial No, its Issues, Warranty Claims, Tasks, Warranty
Coverages and RMAs (an RMA holds a unit in its `items` table). A link that is missing comes back on the next migrate.

**Search.** Ctrl+K reads the fields marked "in global search" of the DocTypes in Global Search Settings. `service/desk/search.py`
marks Serial No `customer`, RMA `customer` and `customer_name`, and Warranty Claim `serial_no`, puts the number of an RMA and
of a Warranty Claim in the index (`show_name_in_global_search`), and adds those two DocTypes to Global Search Settings (the hook
`global_search_doctypes` adds them on a new site). Each is a Property Setter made once, so a company that clears one in
Customize Form keeps it cleared. The index is filled as documents are saved, so the run that makes a setter rebuilds that DocType's
entries.

A phone number is stored as it was typed ("+1 512 555 0142"), and Global Search matches whole words, so "5125550142" found
nothing. Customer and Contact get a hidden Custom Field `phone_digits`, filled on `validate` (`fill_phone_digits`): each number
as digits, and, when it has more than ten, the last ten as well ("15125550142 5125550142"). The same run fills it on the
records that are there, with no save and no new `modified`. A customer's number is its primary contact's mobile, so a customer
is found once its contact is its primary contact.

**Checking it on a site.** `service/desk/__tests__/test_live_front_door.py`: start a test site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`), then
`bench --site erp run-tests --module hub_erp.service.desk.__tests__.test_live_front_door`.

## Service: the case screen

The agent's screen for one customer's report: a unit picker that offers only their units; the link to the chat; an Issue that closes itself when its work is done; and a title that
tells the truth. No ERPNext field is hidden or changed.

- **One call, for any screen.** The serial picker reads `hub_erp.service.customer_summary.get(customer)` (whitelisted, one request). The Customer
  360 page reads the same summary (`summary_of`, see "Service: the Customer 360 page"), so the coverage of a unit and the list of
  open work have one source. It returns:

  | Key | Is |
  | --- | --- |
  | `customer` | `name`, `customer_name`, `phone`, `email`, `address`, `territory`. From the Customer's own copies, else its primary Contact and Address |
  | `units` | Each Serial No of the customer: `serial_no`, `item_code`, `item_name`, `installed_at`, `installation_date`, `parts_covered`, `labor_covered` (0 or 1), `parts_covered_until`, `labor_covered_until` (ISO date or none). The coverage is `coverage.resolve_many`, the rule every screen asks, for all units at once |
  | `issues` | The open Issues (up to 20), then the latest 5 finished ones. `open` says which. `name`, `subject`, `status`, `serial_no`, `opening_date`, `modified` |
  | `claims`, `rmas`, `visits` | The customer's open Warranty Claims, RMAs and visit Tasks (up to 20 each; a visit is a Task that serves a claim) |
  | `hidden` | The DocTypes the caller may not read. Each is read with the caller's own rights (`frappe.get_list`, `has_permission`), so a part they may not read is empty and named here, and a screen can say so rather than show a false zero. Support Team alone cannot read Customer in ERPNext (this app gives it Serial No, see "What Support Team lacks in ERPNext"), so it sees less; give the people at the case screen Stock User too |

- **Serial No picker.** The Issue's Serial No offers only the units whose `customer` is the Issue's customer (`Serial No.customer`, which the
  delivery and `coverage.restamp` keep). With no customer yet, it offers every unit. The **Pick a serial** button (**Change serial** once
  there is one) opens the customer's registered serials with their coverage pills (`public/js/coverage_pill.js`), and Register a serial (see "Service: the pickers of the case").
- **A case on a unit is its owner's.** An Issue that names a unit and no customer takes the unit's owner: the form fills it as soon as the
  unit is there (`issue.js`, also for "Issue +" on a Serial No), and the server on save (`claims.fill_customer_from_unit`, `before_validate`).
  A unit with no owner leaves the customer empty.
- **Conversation.** The Issue's custom field `conversation_url` (Data, URL) holds the link to the chat or call the case came from. The AI
  agent fills it when it opens the Issue. The form shows an **Open chat** button for it (a web address only; it opens in a new tab).
  The Issue's `validate` hook (`claims.check_conversation_url`) refuses a value that is not an http or https web address, such as
  `javascript:alert(1)`.
- **The Issue closes with its work.** When a claim becomes Closed or Cancelled or an RMA becomes Completed or Cancelled, and no other
  work of its Issue is still open (no claim that is not Closed or Cancelled, no RMA past Draft that is not Completed or Cancelled), the
  Issue becomes **Resolved**
  (`claims.resolve_issue_of`, `claims.resolve_issue_of_rma`), with an Info comment on the Issue that names the claim or the RMA. So a
  case solved by a refund or a replacement resolves too, and a repair sent in on an RMA resolves when the unit has gone back, not
  when its claim closes. ERPNext closes
  a Resolved Issue itself after the days in Support Settings. It runs when a visit closes the claim, when a person sets the claim to Closed or Cancelled in its
  form, and when an RMA is cancelled. A Draft RMA is not open work, so deleting one leaves nothing to resolve. ERPNext's own **Maintenance Visit** writes the claim with no hooks, so its submit (`claims.on_maintenance_visit_submit`) asks
  the same question for each claim it serves. An Issue that is already Resolved or Closed stays, and a Closed claim that is saved again without a new status does not resolve an Issue
  that someone reopened. The Issue is saved with the system's rights: the technician who completes a visit may not edit Issues.
- **A person's own claim or visit starts accepted.** A Warranty Claim a person makes starts Open, and a visit Task starts Scheduled, so there
  is no Approve step for one's own work (see "Agent access"). The agent has none of the roles that approve, so its drafts stay Proposed for a person.
- **The title is the real status.** The Workflows do not override the status, so a Warranty Claim reads Open, Work In Progress, Closed or Cancelled, and a
  Task keeps ERPNext's own words. A draft that still waits reads **Proposed** (state Proposed, status Open), in the list and on the form. A claim that a
  visit closed before anyone accepted it reads Closed, not Proposed.
- **A visit starts with a place.** **Book visit** on a claim gives the visit the claim's address and territory, else the customer's primary
  address and territory (see "Service: the visit"). A planned visit from a Maintenance Schedule keeps the schedule's own.

**Checking it.** `service/__tests__/test_customer_summary.py`, `test_claims.py` and `test_visits.py` check the logic with Frappe mocked. The Desk
scripts are checked with vitest (`public/js/__tests__/`, run through `node:vm`, so a test reads the file that ships; `npm test`). `service/__tests__/test_live_case_screen.py`
and `service/agent_access/__tests__/test_live.py` check the call, the Issue that resolves, the visit address and the self-approving Workflow on a test site.

## Service: the case path

A case is a chain of records: the Issue, the Warranty Claim made from it, the Sales Order that bills the claim's items, the shipment
that sends them and the visits of the claim. Every record names the one before it (`issue`, `warranty_claim`), so a form can find the whole
chain. The forms stay the home of the work. This section is the bar that shows where a record stands in its case, and the button of the
step that is next on each form.

- **The Case path bar.** A strip of five steps, **Case, Claim, Order, Shipped, Visit**, on the Issue, Warranty Claim, Sales Order, Delivery Note and
  visit Task forms (a Sales Order and a Delivery Note only when they come from a claim, so an ordinary one is as ERPNext has it). In the dashboard
  of a form with no tabs, and at the top of the first tab of a tabbed form (`public/js/form_section.js`). A done step has a tick and a link to its record; the step that is next is dark and says what to do
  ("Ship items"); later steps are gray; the record on the screen says "(this)". A step the user may not read says "not shown to your role" and is never the next step. The Issue shows no bar until it has a claim.
- **One call, and one rule.** `hub_erp.service.case_path.case_path(doctype, name)` (whitelisted) finds the claim from any record of the chain and returns the
  `steps` (`key`, `state`, `doctype`, `name`, `action`, `this`) and the `next` key. Every record is read with the caller's own rights. The rule is plain Python with no Frappe in it
  (`case_path_rule.py`):

  | Step | Is there | Is done when |
  | --- | --- | --- |
  | Case | The claim serves an Issue | Always: the bar is drawn from a claim |
  | Claim | Always | Always |
  | Order | The claim has an `Add` item or an order | A submitted Sales Order holds every item. Next, with the action "Make Sales Order", while an item is on no Quotation or order, "Submit the order" for a draft, and, while an item is on a Quotation only, "Submit the Quotation" for a draft Quotation and "Make Sales Order from the Quotation" for a submitted one (the step links the Quotation) |
  | Shipped | With Order | Every item has gone out (the rule of "Service: parts and billing" that closes a claim of parts only). Its action is "Ship items" |
  | Visit | Always | A visit exists and every visit is Completed. With no visit it is **optional**, and shows "if needed"; a visit that is booked and not finished is work still to do, with the action "Finish visit" (the step links the visit). "Book visit" is the action only while no visit exists |

  The first step that is not done and not optional is the next step, and the ones after it are to do. A Closed or Cancelled claim has no next step. An Issue's claim is its newest one that is not Cancelled.
- **The next-step buttons**, in the top bar, not under Create, each only when it is a step the form can take:
  - **Issue** (open, saved): **Book visit** (`visits.make_task_of_issue` opens a visit of the case's open claim; with none, the claim is made when the visit is saved, so a visit closed without saving leaves nothing) and **Solved remotely**, while the case has no claim.
  - **Warranty Claim** (not Closed or Cancelled): **Book visit** (`visits.make_task`) and **Make Sales Order** (while an item is on no order). **Make Quotation**, **Make Sales Invoice** and the stock buttons stay under Create.
  - **Sales Order** of a claim (submitted, not Closed or On Hold, with an item still to ship): **Ship items**, the Delivery Note that ERPNext's own Create > Delivery Note opens. That menu item stays.
  - **Visit Task**: **Book visit** is the contractor picker (see "Service: contractors").
- **Solved remotely** (`public/js/solve_remotely.js`, `service/solve_remotely.py`) is for a case that needs no item and no visit. A dialog asks the **Resolution Type** (optional) and what was done (required);
  `hub_erp.service.solve_remotely.solve(issue, resolution, resolution_type)` writes the text (as text, not markup) on the Issue's Resolution Details and the type on `resolution_type`, and sets the Issue **Closed**. It refuses an empty text, an Issue that is Resolved or Closed, a case with a claim or an RMA that is not over (that work closes the case, see "Service: the case screen"), and a type that is missing or disabled.
- **Resolution Type** is the company's list of ways to solve a case without sending anything (the DocType `Resolution Type`, module `Hub ERP`, like RMA Type). A new site starts with "Reset or setting",
  "Guidance given" and "Information given", made once (`resolution_types.py`); staff rename, disable or delete them, and a deleted one is not made again. System Manager manages the list and Support Team reads it. It sits in Quality > Resolution Type in the sidebar.

**Checking it.** `test_case_path_rule.py`, `test_case_path.py`, `test_solve_remotely.py`, `test_resolution_types.py` and the vitest files `case_path.test.js`, `solve_remotely.test.js`, `sales_order.test.js`, `delivery_note.test.js`,
`task.test.js` and `form_section.test.js` check the logic with Frappe mocked. `test_live_case_path.py` and `test_live_solve_remotely.py` check the real chain, the rights and the Issue that closes on a test site.

## Service: the phone page

The technician's page for a phone: "My visits" (today's list) and "One visit" (Call, Navigate, the unit, the problem, the parts, a
timer, the signature and one Complete visit button). It is a Desk Page, `/desk/my-visits` and `/desk/my-visits/<task>`, so it sits inside
Desk's own frame and head, and it has no data of its own. It reads and writes the Task's fields with the signed-in person's rights, so the
claim and its Issue close by the hooks of "Service: the visit".

- **The look.** Built with **frappe-ui** (Button, Badge, Alert, TextInput, Textarea, TabButtons, Skeleton), in Desk's Espresso tokens; the
  setup is shared with the other frappe-ui pages (see "The frappe-ui pages").
- **List** (`phone_visit.my_visits`): the open Tasks that serve a Warranty Claim or a Maintenance Schedule row and are assigned to the
  caller (ERPNext's ToDo), in groups: Today, Earlier, Later, No day planned. Each card has the time window (only the day when the start
  is midnight with no end, as a Maintenance Schedule's visit is), the customer, the address on one line, the unit, and two chips for the claim's Parts and Labor coverage (what the claim says; a visit with no claim has no
  chip). A tap opens the visit; the link is a real address, so a long press opens it in a tab.
- **Visit** (`phone_visit.get_visit`): the customer's name and phone (**Call**, a `tel:` link), the address and **Navigate**, a plain
  Google Maps directions link built from the address (no key, no embedded map), the unit and its coverage, the problem (the claim's
  complaint, else the Task's description, as text), and the claim's Parts rows with their Add or Remove and Covered or Billed. The parts are
  read-only here: they are added on the claim. A visit that is done opens read-only.
- **Timer.** *Start timer* calls `start_visit`: an Open visit becomes Working, and so its claim Work In Progress. The phone counts and
  keeps its start in the browser's storage, so a reload or a sleeping phone loses nothing. *Stop timer* calls `log_time` with the server's
  start; the server takes its own end, so the Timesheet never mixes the phone's clock with the server's. It writes one row on the Task
  (billable by `visits.default_billable`) into the caller's draft Timesheet of that visit, or a new one; a day of stops and starts is one
  Timesheet. One timer is at most 24 hours: a longer one is refused and not billed. When a stop fails, the page offers *Discard timer*,
  which clears the phone's timer and writes nothing (the time is then added on the Task form); a done visit with a running timer
  shows *Discard timer* in place of *Stop timer*.
- **Complete visit** (`phone_visit.complete_visit`): the technician chooses *Done* (Fully Completed) or *Needs another visit* (Partially
  Completed), writes Work Done, the name of who signed, and draws the signature on a canvas. The call sets the Task Completed with those
  fields, as the Desk form does, and `visits.on_task_update` and `claims.resolve_issue_of` do the rest. A running timer is written
  to the Timesheet first; when that fails, the visit is not completed. The signature is a PNG data URL, as the Signature field keeps it, and is refused when it is anything else
  or larger than 400 kB.
- **Rights.** The calls use the caller's rights: they need read on the Task to list or open a visit, write to start or complete it, and
  create on Timesheet to log time. The customer's phone and the address come from `customer_summary.contact_of` and the Address, and
  are left out when the caller may not read them (the page then says so). The page's roles are Projects User, Maintenance User
  and System Manager.
- **Role Profile "Technician"** (made once, with the Service Agent; the company edits or deletes it): Maintenance User, Projects User
  and Stock User. Projects User works Tasks and Timesheets, Maintenance User reads the claim, the Address and the Contact, and Stock User
  reads the Customer and the Serial No. A site that already made the Service Desk gets the profile on its next migrate.
- **Menu.** A row "My visits" in Quality, Maintenance, beside RMA (see "Where the screens are").

**Build.** See "The frappe-ui pages (`frontend/`)" below.

**Checking it.** `service/__tests__/test_phone_visit.py` checks the logic with Frappe mocked, and `frontend/src/**/*.test.js` the screens.
`service/__tests__/test_live_phone_visit.py` checks the calls on a test site as a person with only the Technician roles: the list and
its groups, the visit, the refusals, the timer's Timesheet row and its billable default, and a completed visit that closes the claim and
resolves the Issue: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_phone_visit`.

## The frappe-ui pages (`frontend/`)

Desk pages that are built with frappe-ui share one project, `frontend/`: its own npm package (Vue, frappe-ui, Tailwind 3, Vite;
`package-lock.json`), with one folder for each page in `src/pages/` and what they share in `src/shared/`. The technician's phone
page (`src/pages/my_visits/`, see "Service: the phone page") is the first, and the Customer 360 page (`src/pages/customer_360/`) the second.
`src/pages/coverage_list/` is not a page: it is the list of a coverage's components, a part of the forms and the dialog that show a
coverage (see "Warranty components"), mounted by `public/js/service_coverage.js` with `mountPart`.

| Where | Is |
| --- | --- |
| `src/pages/<page>/main.js` | The page's entry: it puts `window.hub_erp.<page>.mount(host, options)` on the window, with `mountPage(App, host, options)` |
| `src/pages/<page>/` | The page's own components, helpers and tests (`*.test.js`) |
| `src/shared/mount.js` | `mountPage`: gives the element the classes `hub-ui` and `hub-page` (see "Padding" below), provides what Desk gives the app (`host.js`), points frappe-ui's overlays at the element, and returns `show(route)` and `destroy`. `mountPart` does the same for a part of a form or a dialog, with `hub-ui` only, and returns `destroy` |
| `src/shared/host.js`, `i18n.js` | What the app asks Desk for (`call`, `open`, `user`, `storage`, `go`, `now`), and Desk's `__` |
| `src/shared/style.css` | The few rules of Tailwind's reset that a frappe-ui component leans on, inside `.hub-ui` |
| `src/shared/test-setup.js`, `test-support.js` | What jsdom lacks, and fakes of Desk's side for component tests |
| `tailwind.config.js`, `build.mjs` | The one Tailwind and Vite setup. Nothing in them names a page |

- **The look.** frappe-ui's colors, type and radii are the Espresso tokens Desk shares. Desk has Bootstrap's styles, so Tailwind's
  reset is not used, every utility is written under `.hub-ui`, and frappe-ui's overlays (a Select's list, a Dialog) teleport inside
  the page's element (frappe-ui's portal target) and not to `body`. `container` and `prose`, class names Desk may use, are not generated.
  No shop theme, no custom colors.
- **Padding.** Every custom Desk page of this app puts the class `hub-page` (`public/css/hub_page.css`, loaded on every Desk page) on the element
  that holds its content, because a Desk page body has no side padding. Add it to a new page; do not pad the sides page by page.
  `mountPage` adds it to a frappe-ui page's element. The Exploded View viewer in a form is not a page and has no `hub-page`.
- **Add a page.** Make `src/pages/<page>/main.js` (copy `my_visits/main.js`) and its components. Make the Desk page
  (`hub_erp/hub_erp/page/<page>/`), whose script loads `/assets/hub_erp/frontend/<page>/<page>.css` and `.js` with `frappe.require`
  (Frappe adds the version for the cache) and calls `hub_erp.<page>.mount(element, {call, open, user, ...})`, then
  `show(frappe.get_route().slice(1))` on each `on_page_show`. Its calls are whitelisted functions in Python. `build.mjs` finds the page
  by its folder, and the tests by their names.
- **Build.** `node build.mjs` (`npm run build` here) builds each page to `hub_erp/public/frontend/<page>/<page>.js` and `.css`, one classic
  script and one stylesheet; git ignores them. `node build.mjs <page>` builds one. Frappe's `bench build --app hub_erp` runs `yarn build`
  of an app that has a `build` script, after its own bundles, and the app's `package.json` has one: `npm --prefix frontend ci
  --include=dev && npm --prefix frontend run build`. Both image builds already run `bench build --app hub_erp` (the ops kit's
  Dockerfile and `erp-app/test-site/site.Dockerfile`), so they need nothing new, but the build needs network, `yarn` (frappe_docker's image has
  it) and Node 20.19 or newer. Without `node_modules` in the app, Frappe runs `yarn install --frozen-lockfile` first and fails: run the app's
  `npm ci` as the image does. CI runs the tests (`npm ci && npm test` in `frontend/`, Vitest, jsdom and Vue Test Utils) and the build.
- **`@framework/ui`.** Frappe v16's own `apps/frappe/ui` is not used so far: it is a Vite-host package that builds on frappe-ui and pulls in
  its own dependencies (leaflet, cropperjs, vue-flow, CodeMirror), and none of its components (Link, FormLayout, Grid, ActivityTimeline,
  Composer) was on the first page. A page that needs one adds it to this project, with the dependencies it asks for.

## Service: the Customer 360 page

One page for one customer, in Desk's own frame: `/desk/customer-360/<Customer>` (the Desk Page `customer-360`, in `hub_erp/page/customer_360/`).
It is reached from **Selling** (a row beside Customer), from the **Service Desk** Workspace (the shortcut "Customer 360"), and from
the Customer form (**View > Customer 360**). A link may also say `?customer=<Customer>`.

- **One search box.** A name, phone number (typed with or without spaces), email, serial no, or the number of a Sales Order, Delivery Note,
  Sales Invoice, Issue, Warranty Claim or RMA. `hub_erp.service.customer_360.find(query)` answers after a pause in typing, from two letters on
  (a phone is also searched by its digits from four on, in the hidden `phone_digits`). Each DocType is read with the caller's rights and one
  the caller may not read is skipped; a caller who may not read Customer sees the customer's id for its name.
- **The header.** Name, phone, email and address, and the buttons **Call** (`tel:`), **Email** (`mailto:`), **Open chat** (the Conversation of the
  customer's latest case that has one; http and https only) and **New case** (a new Issue for the customer).
- **Right now**: the counts of the open cases, the visits booked, the draft RMAs and the open Sales Orders, and a list of those orders.
  **Machines**: each unit with one coverage chip (Covered, Partly covered, Out of warranty, Not covered, with the dates in its tooltip), chips for the
  open case, claim and RMA that name it, **New case on this serial** (a new Issue with the customer and that unit), and one next step: **Make claim** for a unit with an open case and no claim, **Start RMA** for a unit with no
  open work. **History**: the Service History of the customer's units (`service/history.py`, so every source a company app adds shows too), their
  cases that name no unit, and their RMAs with no line for one of those units (an RMA with one is in that unit's history), by day, newest first (the latest 40 events of the first 25 units).
- **Steps open a draft; the page saves nothing.** Make claim is `claims.make_warranty_claim` and Start RMA is `rma.actions.make_rma`, the calls of the
  Create menu on the Issue and the Serial No, and the draft opens in its form. A step is offered only when the caller may create that document and, for
  Start RMA, may read the Issues, Claims and RMAs that would say the unit is busy.
- **One source.** `customer_360.get(customer)` is `customer_summary.summary_of` (the summary the serial picker reads, with its per-DocType
  rights and `hidden` list), with every open record instead of the first 20, so the counts and steps are right for a big customer, plus `machines`, `now`, `orders`, `chat_url` and `history`. A part the caller may not read is empty and named in `hidden`, and the page says so.
  The Customer's address, which ERPNext keeps with `<br>` line breaks, reads as one line in both.
- **Look and build.** A frappe-ui page, on the shared setup of `frontend/` (see "The frappe-ui pages"): `frontend/src/pages/customer_360/`, built into
  `public/frontend/customer_360/` by `bench build`. Desk's page frame and head hold the app, and frappe-ui draws it: `TextInput`, `Avatar`, `Button`, `Badge`,
  `Alert` and `Skeleton`, in frappe-ui's colours, which are the Espresso tokens Desk shares. No shop theme, no custom colours. Its logic (chips, links,
  timeline, search, steps) is plain modules in `lib/` with tests; the components have tests too (`App.test.js`). `@framework/ui` is not used: none of
  its components fits (its `ActivityTimeline` is the comments and versions of one document, and the History is a merge of events of many).
  The Desk page (`customer_360.js`) gives the app `call` (`find`, `get`), `xcall` (a step asks any whitelisted method for its draft) and `openDraft`.
  It shows the page with the route `[customer, count]`: the count makes the app read the customer again each time the page is shown, since a draft may have
  been made and work may have moved.
- **Existing sites.** The Service Desk Workspace is made once, so `service/patches/add_customer_360_shortcut.py` adds the shortcut to a site that has
  it, unless the company deleted the Workspace or arranged it without "Find a customer".

**Checking it.** `service/__tests__/test_customer_360.py` (Frappe mocked), `frontend/src/pages/customer_360/` (`npm test` in `frontend/`: the logic and the
components) and `public/js/__tests__/customer.test.js` and `customer_360_page.test.js` (`npm test` here: the Desk scripts). On a test site: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_customer_360`.

## Run the front door

Each function is `bench --site <site> execute hub_erp.front_door.<module>.<function>`. A failure prints
its message and exits with status 1. Progress goes to stderr.

| Function | Arguments | Does |
| --- | --- | --- |
| `setup.apply` | `erp_url`, `client_secret`, `hub_url`, `desk_url=None`, `open_webui_url=None`, `open_webui_client_secret=None`, `desk_client_secret=None`, `desk_program_url=None` | Always: makes the roles of `hub_erp_roles`; gives a new UUID to each user whose `frappe` row is not a UUID; sets the Social Login Key `frappe` (its `base_url` is the issuer; the key stays off); writes `host_name` = `erp_url`; makes the OAuth Client `hub_erp_client_id` (redirect `<hub_url>/signin-erp`, allowed roles `hub_erp_roles`, no Allow/Deny screen) and writes the site config keys `hub_url` and `desk_url`. `client_secret` is the Hub's `Auth:Erp:ClientSecret`, at least 32 characters, because it signs the ID token. With `open_webui_url` (needs `open_webui_client_secret`) makes the OAuth Client `open-webui` (redirect `<open_webui_url>/oauth/oidc/callback`), and `desk_program_url` (needs `desk_client_secret`) makes the OAuth Client `desk` (redirect `<desk_program_url>/desk/callback`, the address the desk program sends; `desk_url` stays Chatwoot's origin for the site config). Both: Authorization Code, scopes `all openid`, no Allow/Deny screen, allowed roles `hub_erp_roles`, secret at least 32 characters. A second run finds each by name and updates it, so there is one of each |
| `email.apply_email` | none (reads the environment) | The one outgoing Email Account, `hub_erp_email_account`, set as the default outgoing account. System Settings: email-link sign-in on, the link good for 10 minutes, 30 asks an hour. Frappe logs in to the SMTP server when it saves the account. Port 465 uses SSL; any other port uses STARTTLS. Password sign-in stays on |
| `passwords.lock_passwords` | none | Turns password sign-in off, the Administrator's too. Refused while email-link sign-in is off. The break-glass is `bench --site <site> browse --user Administrator` |
| `passwords.unlock_passwords` | none | Turns password sign-in on again |

Run `apply` with `erp_url`, `client_secret`, `hub_url` and `desk_url`. When the ERP moves to another
host, run `apply` again with the new `erp_url`.

The Hub's API user is not a function of its own. Site setup (`site_setup.run.run`, step 6) makes it,
and prints a new key pair on stdout as `HUB_API_PAIR <key> <secret>`, for the setup script to write
into the Hub's settings (`Auth:Erp:ApiKey`, `Auth:Erp:ApiSecret`). With the known pair in
`HUB_API_KEY` and `HUB_API_SECRET` still the user's, it keeps it and prints nothing.

The role `Hub User Manager` has no desk access. It may read, create and change User at permission
level 0, and read User at level 1, because the User roles table is a level 1 field. Each run sets those
rights again. It keeps a permission row that is already there, made by hand or by an earlier run, and
makes only a missing one. It deletes a row of the role on any other DocType or level.

## Environment keys

The company's site setup script passes each setting as an environment variable, never on a command
line. Each one comes from an `ERPNEXT_<NAME>` key of `secrets/<env>.env`, passed as `<NAME>`.

| Key | Read by | What it is |
| --- | --- | --- |
| `HUB_ERP_ENV` | `email.apply_email` | `dev` or `prod`: which `secrets/<env>.env` the settings came from. Dev may leave the SMTP keys empty |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SENDER` | `email.apply_email` | The mail server. Prod needs all five. Dev with `SMTP_HOST` empty makes no Email Account |
| `HUB_API_KEY`, `HUB_API_SECRET` | `load_known_pair`, `site_setup.run` | The API pair the Hub holds now, if any |
| `BRAND_NAME`, `BRAND_LOGO_FILE` | `site_setup.run` (brand) | The company's name and the logo's file name, from the company's `brand/brand.env`. Both needed |
| `BRAND_LOGO_PATH` | `site_setup.run` (brand) | Where the setup script copied the logo inside the container. Needed |
| `S3_BUCKET` | `site_setup.run` (S3) | The bucket for attachments and backups. Empty: files stay on the site's volume (prod warns). Read only with the S3 app installed |
| `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | `site_setup.run` (S3) | The bucket's endpoint, region and key. Needed when `S3_BUCKET` is set |
| `S3_BACKUP_RETENTION_DAYS`, `S3_BACKUP_CRON` | `site_setup.run` (S3) | Days the bucket keeps a daily backup (1 or more), and when the backup runs (cron, site time). Empty: 30 and `0 2 * * *` |

The brand keys are not secrets: the setup script reads them from the company's `brand/` folder, not
from `secrets/<env>.env`. A missing key stops setup with its name: `ERPNEXT_<NAME> must be set in
secrets/<env>.env.`, or `<NAME> is empty.` for a brand key.

## Install it in the ERPNext image

Hub Core ships this app as a small files-only image on GitHub's image registry (GHCR),
`ghcr.io/lateef-khan/hub-erp:<version>`, one tag for each release. `<version>` is the release tag
without the leading `v`: tag `v1.2.0` makes `hub-erp:1.2.0`. The image is `FROM scratch`: it holds the
app's source at `/hub_erp` and nothing else. It is not a base image. The company's ERPNext image still
starts from its own frappe_docker build, and copies the app in.

Hub Core is private, so the registry needs a login. Use a classic personal access token with
`read:packages`, the same token that reads the `hub-desk`
image:

```sh
echo "$HUB_CORE_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
```

The company's ERPNext Dockerfile, after frappe_docker's image and before the company app:

```dockerfile
# Which Hub Core release to take (for tag v1.2.0, 1.2.0): one with a hub-erp image, and the same
# version as the Hub's packages. Hub Core is private, so pulling the image needs a login.
ARG HUB_CORE_VERSION=unset
# registry (default) or local
ARG HUB_ERP_SOURCE=registry

# Both sources give the same files: /hub_erp.
FROM ghcr.io/lateef-khan/hub-erp:${HUB_CORE_VERSION} AS hub-erp-registry

FROM scratch AS hub-erp-local
COPY --from=hub-core hub_erp /hub_erp

FROM hub-erp-${HUB_ERP_SOURCE} AS hub-erp

# The company's frappe_docker image: Frappe and the apps in its apps.json. hub_erp requires webshop, which
# requires payments, so apps.json lists both (on their version-16 branches), after erpnext.
FROM frappe

# tesseract, a program (not a Python package), for the Exploded View import to read the callout numbers.
USER root
RUN apt-get update \
    && apt-get install --yes --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
USER frappe

COPY --from=hub-erp --chown=frappe:root /hub_erp apps/hub_erp
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/hub_erp

# The company app, which names hub_erp in required_apps.
COPY --chown=frappe:root acme_custom apps/acme_custom
RUN ./env/bin/pip install --no-cache-dir --no-deps -e apps/acme_custom

# frappe_docker wrote sites/apps.txt and built the assets before these apps were here. List every app
# again, and run Frappe's asset build for each new app: it links the app's public folder into assets/.
# The assets live in /home/frappe/frappe-bench/assets, and the entrypoint links sites/assets to them on
# every start, so link it the same way for the build.
RUN ls -1 apps > sites/apps.txt \
    && ln -s /home/frappe/frappe-bench/assets sites/assets \
    && (cd apps/hub_erp && npm ci --omit=dev --ignore-scripts --no-audit --no-fund) \
    && ESBUILD_TARGET=es2020 bench build --app hub_erp \
    && bench build --app acme_custom \
    && rm sites/assets
```

The `npm ci` line and `ESBUILD_TARGET=es2020` are for the Item Explorer page's grid (see "Item Explorer"): without
them the bundle does not build. The ops kit's image Dockerfile has both. The same `bench build --app hub_erp` also builds the
phone page (see "Service: the phone page"): `yarn` and network must be there, as they are in frappe_docker's image.

Build it with the version:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> .
```

Then install the company app on the site. It brings `hub_erp` with it:

```sh
bench --site <site> install-app acme_custom
```

To take a newer Hub Core release, change `HUB_CORE_VERSION`, rebuild, and run `bench --site <site>
migrate`.

### Local development

To try a change to this app before there is a release, build from a checkout of Hub Core at
`../hub-core`. The Dockerfile reads its `erp-app` folder as a second build context instead of pulling
the image, and needs no login:

```sh
if [ -n "${HUB_CORE_LOCAL:-}" ]; then
  set -- --build-arg HUB_ERP_SOURCE=local --build-context hub-core=../hub-core/erp-app
else
  set -- --build-arg HUB_CORE_VERSION=<version>
fi
docker build "$@" .
```

Run it with `HUB_CORE_LOCAL=1` for the checkout. In Docker Compose, give the `build` section
`additional_contexts: { hub-core: ../hub-core/erp-app }` and `args: { HUB_ERP_SOURCE: local }` in an
override file that only local development uses, because Compose fails on a context path that does
not exist.

## Tests

The tests run with pytest alone: no bench, no site. `conftest.py` puts a mock in place of `frappe`,
and each test patches what it needs.

```sh
cd erp-app/hub_erp
python -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest
```

They prove the logic. They do not prove Frappe accepts the values; for that, install the app on a
site. Format with tabs: `ruff format` and `ruff check` read `pyproject.toml`. CI runs the tests and
ruff, the JavaScript tests (`npm test` here, and `npm ci && npm test` in `frontend/` for the phone page), the finished good filter's browser
check (see "Finished good filter"), builds the files image, and builds the phone page (`npm run build`).

## Layout

```
erp-app/
  Dockerfile                  the files image (ghcr.io/lateef-khan/hub-erp)
  hub_erp/                    the app (pyproject.toml, this README)
    package.json  .npmrc      the Desk bundles' npm packages (TanStack) and the JavaScript tests (Vitest)
    frontend/                 the frappe-ui pages: one Vite project, a folder for each page in src/pages/, built by `npm run build` (see "The frappe-ui pages")
    browser-check/            the shop finished good filter in headless Chrome, against Webshop's script (`npm run check:shop`)
    conftest.py               puts a mock in place of frappe when it is not installed
    hub_erp/                  the Python package
      hooks.py  modules.txt  patches.txt  templates/
      public/                 the Desk scripts and the app drawer icons, served at /assets/hub_erp/
      hub_erp/                the one Frappe Module, "Hub ERP": every DocType, page and report of the app (the module's folder is its scrubbed name)
      <feature>/              front_door, hub_api, site_setup, branding, module_access, external_apps, purchasing, ...
        <thing>.py            the code
        types/<type_name>.py  the feature's types, one type per file
        __tests__/test_<thing>.py
```
