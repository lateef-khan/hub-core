# The ERP app (hub_erp)

The docs of `hub_erp`, the Frappe app in `erp-app/hub_erp/`. What the app is, how to install it and how to
run its tests are in its [README](../../erp-app/hub_erp/README.md). One file for each topic; the service side
has its own folder.

## Start here

- [What it adds](what-it-adds.md): The table of every folder of the app and what it does
- [Upgrading](upgrading.md): What a company does by hand when a version of `hub_erp` changes data it already has
- [Install it in the ERPNext image](install.md): The files-only image, the Dockerfile lines, a release and local development
- [Run the front door](run-the-front-door.md): The `bench execute` calls that make the roles, the OAuth Client and the API user
- [Environment keys](environment-keys.md): The `ERPNEXT_<NAME>` keys the company's site setup script passes
- [The company app's hooks](company-hooks.md): The hook keys the company app sets in its `hooks.py`
- [Merged jobs](merged-jobs.md): One background job that many requests share, so a burst never fills Frappe's queue
- [Phone numbers](phone.md): Every phone number saved in one form, the save hook for all DocTypes, Frappe's Phone control on each phone field, and the search it allows
- [State / Province](state-province.md): Every state or province is a drop-down of the country's states that shows the name and keeps the code (`TX`), from ISO 3166-2 in ERPNext's Code List, checked again on every save
- [External API clients](external-api.md): Python clients of Hub Core's mail server and of one Open WebUI agent, for a company app's own code
- [Partner API addresses](partner-api.md): `/api/ext/<name>/v<N>/<job>`, the web server's short address for a company's versioned API method, and how to add one
- [Search](search.md): One search rule for each DocType, one engine for every Link box and Hub Core search box, the indexes it reads, and how to add a DocType

## Site setup

- [Site setup](site-setup.md): `site_setup.run`: the setup wizard and each step, in order
- [Site defaults](site-defaults.md): System Settings, Print Settings and CRM defaults set on install and migrate
- [Brand](brand.md): The company's name and logo in Frappe's settings, and the theme of one main color
- [The company's sign-in page](sign-in-page.md): A company app's own page at `/login`, on Frappe's own sign-in
- [Frappe's own links](frappe-links.md): Frappe's documents, forum and support links taken out of the Desk
- [Module access](module-access.md): Each user's blocked modules, worked out from their roles
- [Usernames](usernames.md): A new user's username is their first name
- [S3](s3.md): The bucket for attachments and backups, and four fixes to the S3 app
- [App drawer](app-drawer.md): Names and icons of the apps screen and the app switcher
- [External apps](external-apps.md): Apps the drawer opens in a frame inside ERPNext
- [Where the screens are](screens.md): Each Hub ERP screen as a row in the ERPNext sidebar
- [Review Workflows](review-workflows.md): Where an AI agent's draft claim or Task waits for a person, and what holds a person's final say
- [Role choices](access.md): The roles each Hub Core screen or action uses, and how the company app names its own

## Items, shop and stock

- [Supplier part numbers](supplier-part-numbers.md): Many suppliers for an Item, found by any of their part numbers
- [Barcodes](barcodes.md): Item Barcodes and the Part Label and Bin Label print formats
- [Spec attributes](spec-attributes.md): Descriptive attributes of a part that make no variants
- [Typed attachments](typed-attachments.md): A kind and a language for any attached file
- [Item Explorer](item-explorer.md): The Desk page that lists Items and BOM parts with stock and compare
- [Exploded View](exploded-view.md): A machine drawing with hotspots, its importer and viewer
- [Shop](shop/index.md): Frappe's Webshop made ready to sell parts
- [Ship queue](ship-queue.md): Stages, pick sheets and Reserve stock on the Sales Order list
- [Fulfillment points](fulfillment-points.md): Each order line's point (Ship, Pickup or Partner), its warehouse, Hand over for a pickup, each point's own tabs, and sending a Partner point's work to its partner
- [Maps](maps.md): Address services, geocoding, tiles and the shared map
- [Tree picker](tree-picker.md): The tree under every Link field whose list is a tree, and every Table MultiSelect whose child table links to one
- [Tree picker: loading and rights](tree-picker-loading.md): How the tree picker's rows load, how typed text searches, and which rows a person sees
- [Tree picker: the code](tree-picker-code.md): The tree picker's files, and the Frappe built-ins checked
- [AI agent users](ai-agent-users.md): One ERPNext user, role and key per AI agent, its rights set live in ERPNext by the agent's role
- [AI agent rights](ai-agent-rights/index.md): What an AI agent's key may do (only what its own role allows), what to do when a key leaks, and how an admin changes a right
- [Layout menu groups](layout-menu-groups.md): Saved layouts of a list shown as submenus in its layout menu, for any DocType an app lists in its hooks
- [Price floor](price-floor.md): A Floor Price List on a Price List that stops a Sales Order or Quotation line below it, and the Quick Price drop-down
- [Workflow guards](workflow-guards.md): Two boxes on Frappe's Workflow that hold a plain Submit and an API edit to the Workflow, how to write a condition that reads other records, and an example approval of free warranty parts
- [Shipping %](shipping-percent.md): A percent of the net total as the charge of a Shipping Rule band, for "over 100 is 15%"
- [Tax service](tax-service.md): A tax provider (Avalara first) fills the tax row of a quote, order or invoice

## Purchasing

- [Purchasing settings](purchasing-settings.md): Order cycle fields and the Purchasing section of Buying Settings
- [Usage](usage.md): Daily usage of each stock item, from the Stock Ledger
- [Ordering](ordering.md): The draft Purchase Orders made for the parts that are due
- [Retiring a part](retiring-a-part.md): Allow Purchase off, and the checks that go with it
- [Purchasing](purchasing.md): Who a PO is mailed to, the Excel and the Sent state
- [Supplier PI](supplier-pi.md): A supplier's proforma invoice on Supplier Quotation
- [Apply a supplier's PI](apply-supplier-pi.md): The Apply button that writes a PI's prices to the draft PO

## Service

- [Service](service/index.md): The service side: warranty coverage, the claim, visits, dealers, contractors, parts and billing, RMA and their screens
- [The frappe-ui pages](frappe-ui-pages.md): The `frontend/` project that builds the Vue pages
