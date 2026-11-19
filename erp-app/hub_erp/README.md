# hub_erp

A Frappe v16 app for a company whose ERPNext is the front door. Staff sign in to the ERP,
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

## Install

Hub Core ships this app as a files-only image, `ghcr.io/lateef-khan/hub-erp:<version>`. The company's ERPNext image copies it in. Build with the version, then install the company app, which brings `hub_erp` with it:

```sh
docker build --build-arg HUB_CORE_VERSION=<version> .
bench --site <site> install-app <company app>
```

The Dockerfile lines, the registry login and local development are in [Install it in the ERPNext image](docs/install.md).

## Run

Each setup call is `bench --site <site> execute hub_erp.front_door.<module>.<function>`. See [Run the front door](docs/run-the-front-door.md), [AI reader user](docs/ai-reader-user.md) and [Site setup](docs/site-setup.md).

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
ruff, the JavaScript tests (`npm test` here, and `npm ci && npm test` in `frontend/` for Field Service and the Item Explorer grid and item picker), the finished good filter's browser
check (see [Finished good filter](docs/shop.md#finished-good-filter-shopfinished_good_filterpy)), builds the files image, and builds the frappe-ui pages (`npm run build`).

## Layout

```
erp-app/
  Dockerfile                  the files image (ghcr.io/lateef-khan/hub-erp)
  hub_erp/                    the app (pyproject.toml, this README, docs/)
    docs/                     one file for each topic (see the index below); docs/service/ for the service side
    package.json  .npmrc      the Desk bundles' npm packages (TanStack) and the JavaScript tests (Vitest)
    frontend/                 the frappe-ui pages: one Vite project, a folder for each page in src/pages/, built by `npm run build` (see docs/frappe-ui-pages.md)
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

## Docs

One file for each topic, in `docs/`.

### Start here

- [What it adds](docs/what-it-adds.md): The table of every folder of the app and what it does
- [Install it in the ERPNext image](docs/install.md): The files-only image, the Dockerfile lines, a release and local development
- [Run the front door](docs/run-the-front-door.md): The `bench execute` calls that make the roles, the OAuth Client and the API user
- [Environment keys](docs/environment-keys.md): The `ERPNEXT_<NAME>` keys the company's site setup script passes
- [The company app's hooks](docs/company-hooks.md): The hook keys the company app sets in its `hooks.py`
- [Merged jobs](docs/merged-jobs.md): One background job that many requests share, so a burst never fills Frappe's queue
- [Phone numbers](docs/phone.md): Every phone number saved in one form, the save hook for all DocTypes, Frappe's Phone control on each phone field, and the search it allows
- [State / Province](docs/state-province.md): Every state or province is a drop-down of the country's states that shows the name and keeps the code (`TX`), from ISO 3166-2 in ERPNext's Code List, checked again on every save
- [Search](docs/search.md): One search rule for each DocType, one engine for every Link box and Hub Core search box, the indexes it reads, and how to add a DocType

### Site setup

- [Site setup](docs/site-setup.md): `site_setup.run`: the setup wizard and each step, in order
- [Site defaults](docs/site-defaults.md): System Settings, Print Settings and CRM defaults set on install and migrate
- [Brand](docs/brand.md): The company's name and logo in Frappe's settings, and the theme of one main color
- [The company's sign-in page](docs/sign-in-page.md): A company app's own page at `/login`, on Frappe's own sign-in
- [Frappe's own links](docs/frappe-links.md): Frappe's documents, forum and support links taken out of the Desk
- [Module access](docs/module-access.md): Each user's blocked modules, worked out from their roles
- [Usernames](docs/usernames.md): A new user's username is their first name
- [S3](docs/s3.md): The bucket for attachments and backups, and four fixes to the S3 app
- [App drawer](docs/app-drawer.md): Names and icons of the apps screen and the app switcher
- [External apps](docs/external-apps.md): Apps the drawer opens in a frame inside ERPNext
- [Where the screens are](docs/screens.md): Each Hub ERP screen as a row in the ERPNext sidebar
- [Agent access](docs/agent-access.md): The AI agent's user, its role and the review Workflows
- [Role choices](docs/access.md): The roles each Hub Core screen or action uses, and how the company app names its own

### Items, shop and stock

- [Supplier part numbers](docs/supplier-part-numbers.md): Many suppliers for an Item, found by any of their part numbers
- [Barcodes](docs/barcodes.md): Item Barcodes and the Part Label and Bin Label print formats
- [Spec attributes](docs/spec-attributes.md): Descriptive attributes of a part that make no variants
- [Typed attachments](docs/typed-attachments.md): A kind and a language for any attached file
- [Item Explorer](docs/item-explorer.md): The Desk page that lists Items and BOM parts with stock and compare
- [Exploded View](docs/exploded-view.md): A machine drawing with hotspots, its importer and viewer
- [Shop](docs/shop.md): Frappe's Webshop made ready to sell parts
- [Ship queue](docs/ship-queue.md): Stages, pick sheets and Reserve stock on the Sales Order list
- [Fulfillment points](docs/fulfillment-points.md): Each order line's point (Ship, Pickup or Partner), its warehouse, Hand over for a pickup, each point's own tabs, and sending a Partner point's work to its partner
- [Maps](docs/maps.md): Address services, geocoding, tiles and the shared map
- [Tree picker](docs/tree-picker.md): The tree under every Link field whose list is a tree
- [AI reader user](docs/ai-reader-user.md): The one user the company's AI tools read ERPNext as
- [AI agent users](docs/ai-agent-users.md): One ERPNext user, role and key per AI agent, its rights set live in ERPNext, and the guard that keeps it to reading
- [Layout menu groups](docs/layout-menu-groups.md): Saved layouts of a list shown as submenus in its layout menu, for any DocType an app lists in its hooks
- [Price floor](docs/price-floor.md): A Floor Price List on a Price List that stops a Sales Order or Quotation line below it, and the Quick Price drop-down
- [Workflow guards](docs/workflow-guards.md): Two boxes on Frappe's Workflow that hold a plain Submit and an API edit to the Workflow, how to write a condition that reads other records, and an example approval of free warranty parts
- [Shipping %](docs/shipping-percent.md): A percent of the net total as the charge of a Shipping Rule band, for "over 100 is 15%"
- [Tax service](docs/tax-service.md): A tax provider (Avalara first) fills the tax row of a quote, order or invoice

### Purchasing

- [Purchasing settings](docs/purchasing-settings.md): Order cycle fields and the Purchasing section of Buying Settings
- [Usage](docs/usage.md): Daily usage of each stock item, from the Stock Ledger
- [Ordering](docs/ordering.md): The draft Purchase Orders made for the parts that are due
- [Retiring a part](docs/retiring-a-part.md): Allow Purchase off, and the checks that go with it
- [Purchasing](docs/purchasing.md): Who a PO is mailed to, the Excel and the Sent state
- [Supplier PI](docs/supplier-pi.md): A supplier's proforma invoice on Supplier Quotation
- [Apply a supplier's PI](docs/apply-supplier-pi.md): The Apply button that writes a PI's prices to the draft PO

### Service

- [Warranty coverage](docs/service/warranty-coverage.md): The Warranty Coverage record and its API
- [Intake and order](docs/service/intake-and-order.md): The Issue, the Warranty Claim and the coverage they show
- [The warranty gate](docs/service/warranty-gate.md): When a part or labor is free, and the approver's override
- [Installed base](docs/service/installed-base.md): Installed units and the service history reports
- [The visit](docs/service/visit.md): A technician's trip to a unit, as an ERPNext Task
- [Dealers](docs/service/dealers.md): Dealers as Customers, and what a delivery to one means
- [Contractors](docs/service/contractors.md): Outside repair companies, assignment rules and offers
- [Parts and billing](docs/service/parts-and-billing.md): A claim's Quotation, Sales Order, Sales Invoice and Stock Entry
- [The pickers of the case](docs/service/pickers.md): Pick a serial, Register a serial and Send items
- [RMA](docs/service/rma.md): The return authorization and its four outcomes
- [The front door](docs/service/front-door.md): The Service Desk Workspace and search
- [Rights by screen](docs/service/rights-by-screen.md): What a person needs for each service screen, for a company to grant
- [The case screen](docs/service/case-screen.md): The agent's screen for one customer's report
- [The case path](docs/service/case-path.md): How the records of one case link to each other
- [Field Service](docs/service/field-service.md): The page of the technician and of the contractor, `/field-service`
- [A contractor's Purchase Orders and Purchase Invoices](docs/service/contractor-money.md): ERPNext's two portal rows, opening Hub Core's Vue pages for everyone who is shown them (a Supplier user, contractor or not, and a desk user)
- [The Customer summary and search](docs/service/customer-360.md): The Customer list's one search box, and the summary at the top of the Customer form
- [The frappe-ui pages](docs/frappe-ui-pages.md): The `frontend/` project that builds the Vue pages
