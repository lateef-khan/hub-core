# Service: Field Service

Field Service is the page of the technician and of the contractor: the jobs assigned to them ("Jobs", with Today, Earlier, Later, No day planned and Done), and "One job"
(Call, Navigate, the unit, the problem, the parts, a timer, the signature and one Complete job button; a contractor has hours in place of the timer, and a Finish job button, see
[A contractor's Field Service](#a-contractors-field-service)). It is a website page,
`/field-service` and `/field-service/<job>` (`www/field-service.html` and `www/field_service.py`, and a `website_route_rules` row), inside ERPNext's portal (see
**The frame** below), with no Desk frame, and it has no data of its own. It reads and writes the Task's fields with the signed-in person's rights, so the claim and its Issue close by the
hooks of [The visit](visit.md). The page says "job"; ERPNext keeps "visit" and the Task (see the glossary's Field service group, and
[ADR 0018](../../../../docs/adr/0018-field-service-is-one-website-page-for-staff-and-contractors.md)). It replaces the Desk page "My visits".

- **Who.** Anyone who may read a Task, and every contractor user (below), opens the page. The app drawer shows the Portal tile (`add_to_apps_screen` with
  `service/field_service.has_app_permission`) to the people the portal menu shows the "Field Service" row to (Entry, below). A guest goes to the login page and back to the job they asked for. A
  signed-in person who may not read a Task and is no contractor user, a Customer for one, gets a permission error (403) that says "Field Service is for field staff and contractors. Ask the office if you need access." There is one list for everyone, the jobs assigned to the
  person: office staff who want every job use ERPNext's Task list, and assigning stays there too.
- **The frame.** Field Service is inside ERPNext's portal, the one portal: the page extends Frappe's portal page (`templates/web.html`), so the website header (the company's logo, and the person's menu
  with My Account, Log out, Switch To Desk and Apps), the portal side menu (the Portal Settings rows, with "Field Service" marked) and the footer stay around it, and the app fills the content area
  (`www/field-service.html`; `www/field_service.py` sets `show_sidebar`). The app has no frame, header or user menu of its own: the portal's header is the user menu, and the portal's theme is the
  page's theme. On a phone the portal's side menu is behind the header's menu button. The only frame the app draws is a red bar when the browser is offline (below), and, for a contractor user, a row of tabs
  at the top (**Where**, below).
- **The look.** Built with **frappe-ui** (Button, Badge, Alert, TextInput, Textarea, TabButtons, Skeleton, Dropdown), with the frappe-ui setup shared with the other pages (see
  [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)). Every rule of the page's CSS is under `.hub-ui` and Tailwind's reset is off, so the portal's own styles and the app's do not
  touch each other. The layout is the same on every screen size: the day tabs (Today, Earlier, Later, No day planned, Done; a contractor user also has Offers) are one row at the top of the job list, which scrolls
  sideways when the screen is narrow. A job has a **Back to jobs** link at the top. A technician has Jobs only, so nothing else.
- **List** (`phone_visit.my_visits`): the open Tasks that serve a Warranty Claim or a Maintenance Schedule row and are assigned to the
  caller (ERPNext's Assign To, a ToDo), in the tabs Today, Earlier, Later and No day planned. Each card has the time window (only the day when the start
  is midnight with no end, as a Maintenance Schedule's visit is), the customer, the address on one line, the unit, and a chip for each component of the unit's coverage on the claim's Issue Date (what the claim says; a visit with no claim has no
  chip). A tap opens the job; the link is a real address, so a long press opens it in a tab. The one search box (customer, serial or claim) is
  `search` of the call; the tab and the search are in the address.
- **Done** (`phone_visit.done_visits`): every finished job assigned to the caller, the last one completed first (the Task's Completed On), 20 at a time: the list is the shared virtual list
  (see [the frappe-ui pages](../frappe-ui-pages.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)), which draws the cards on screen and loads the next page
  before the user reaches the end. Read-only.
- **A job taken away.** When the office assigns a job to someone else, or cancels it, ERPNext cancels the caller's assignment (their ToDo becomes Cancelled) and the Task goes on
  for whoever has it. A job whose assignment to the caller is Cancelled, with no other live one, is in the caller's Done as **Cancelled**: its title, its time and its model, and no
  customer, address, serial no, problem or parts (`phone_visit.taken_away`). The caller may not start or complete it, and the job screen is read-only. It is never in the open tabs. A job
  given back (a new live assignment) is theirs again.
- **Job** (`phone_visit.get_visit`), in three tabs. *Details*: the customer's name and phone (**Call**, a `tel:` link), the address and
  **Navigate**, a plain Google Maps directions link built from the address (no key, no embedded map), the unit and its coverage, and the
  problem (the claim's complaint, else the Task's description, as text). *Parts*: the claim's Parts rows with their Add or Remove and Covered or
  Billed, read-only: they are added on the claim. *Finish*: the timer and the form (*Result* for a job that is done, read-only).
- **Timer.** *Start timer* calls `start_visit`: an Open visit becomes Working, and so its claim Work In Progress. The phone counts and
  keeps its start in the browser's storage, so a reload or a sleeping phone loses nothing. *Stop timer* calls `log_time` with the server's
  start; the server takes its own end, so the Timesheet never mixes the phone's clock with the server's. It writes one row on the Task
  (billable by `visits.default_billable`) into the caller's draft Timesheet of that visit, or a new one; a day of stops and starts is one
  Timesheet. One timer is at most 24 hours: a longer one is refused and not billed. When a stop fails, the page offers *Discard timer*,
  which clears the phone's timer and writes nothing (the time is then added on the Task form); a done visit with a running timer
  shows *Discard timer* in place of *Stop timer*.
- **Complete job** (`phone_visit.complete_visit`): the technician chooses *Done* (Fully Completed) or *Needs another visit* (Partially
  Completed), writes Work Done, the name of who signed, and draws the signature on a canvas (black ink on white paper in every theme,
  because the picture is printed). The call sets the Task Completed with those
  fields, as the Desk form does, and `visits.on_task_update` and `claims.resolve_issue_of` do the rest. A running timer is written
  to the Timesheet first; when that fails, the job is not completed. The signature is a PNG data URL, as the Signature field keeps it, and is refused when it is anything else
  or larger than 400 kB.
- **No connection.** There is no offline mode. When the browser is offline, a red bar says "No connection. Your changes are not saved." with
  **Retry**, which reads the screen again; the timer keeps counting in the browser's storage.
- **Home screen.** `public/field_service/manifest.json` and its icons make "Add to Home Screen" give a Field Service icon (an installable web
  app). There is no service worker, so nothing is kept for offline.
- **Rights.** A technician's calls use the caller's rights: they need read on the Task to list or open a job, write to start or complete it, and
  create on Timesheet to log time. The customer's phone and the address come from `customer_summary.contact_of` and the Address, and
  are left out when the caller may not read them (the page then says so).
- **Role Profile "Technician"** (made once, with the Service Agent; the company edits or deletes it): Maintenance User, Projects User
  and Stock User. Projects User works Tasks and Timesheets, Maintenance User reads the claim, the Address and the Contact, and Stock User
  reads the Customer and the Serial No. A site that already made the Service Desk gets the profile on its next migrate.
- **Entry.** One way in for everyone: ERPNext's own portal at `/portal`, whose menu has a "Field Service" row. It is `/portal` and not `/me`, because `/portal` is the
  portal home with the menu as its sidebar and `/me` is the account page. A technician opens the portal from the app drawer's
  Portal tile; a contractor user lands on the portal after sign-in, like everyone, and opens the page from the same row. The row shows by role: Projects User, the role that works Tasks in the Technician and Service Agent
  profiles (a `portal_menu_items` row in `hooks.py`), and Supplier (below). Frappe gates a portal menu row by role only, so the tile follows the same rule: it reads
  the roles of the Field Service rows from the hooks. A person who may read a Task by another role gets neither the tile nor the row, and opens the page from its address.
  There is no sidebar row or workspace list for it in ERPNext: the patch `service/patches/remove_my_visits.py` deletes the old Page `my-visits`, its Quality sidebar row and the Service Desk's "My visits" quick list, and an old `/desk/my-visits` link goes nowhere.

## A contractor's Field Service

A **contractor user** is a person the office added to the **Portal Users** of a Supplier that is a contractor (in the contractor group of Support Settings, or under it) and that is not
disabled. They are a website user, so they have no Desk and no right on a Task, a Warranty Claim, an Address or a Contact. `service/contractors/contractor_user.py` says who they are:
`contractors_of(user)` is their contractors, read from the database on every call and kept nowhere. Disabling the Supplier, moving it out of the group or removing the Portal User ends the
access at the person's next request. See [ADR 0019](../../../../docs/adr/0019-contractors-are-erpnext-website-users-on-supplier-portal-users.md).

- **Logins.** One login for each person, added by the office to the Portal Users table of the Supplier form. Whoever may edit the Supplier (ERPNext's own rule) adds and removes logins. There is no
  sign-up: a person who makes an account on the site is a Customer, and opening Field Service gives them that same permission error.
- **Landing.** Hub Core sets no landing rule for contractors. The password sign-in and the "Login with email link" (`/signin?key=...`) both follow Frappe's own landing, so they land
  the same way: a contractor user lands on the portal at `/portal`, and a website user with no Supplier lands on `/me`. A contractor opens Field Service from the portal menu row (below).
- **Menu.** ERPNext's portal menu gets a "Field Service" row for the role Supplier (`standard_portal_menu_items` in `hooks.py`; Portal Settings adds it on migrate), as it has one
  for Projects User (above). ERPNext's own Supplier rows (Request for Quotations, Supplier Quotation, Purchase Orders, Purchase Invoices) stay on: Hub Core turns off no ERPNext
  portal row, and a company that wants one off unticks it in Portal Settings itself.
- **The calls** are `service/contractors/portal.py`, under the same names as `phone_visit`'s (`my_visits`, `done_visits`, `get_visit`), and the page makes them in place of `phone_visit`'s when
  the page's boot data says `is_contractor` (`lib/page_options.js`). Each call first checks that the caller has a contractor, and that the job is one of their contractors'; another company's job,
  a job that is not there and a Task that is no visit all give the same "This job is not yours." Then it reads and writes with the permission check skipped (a contractor user has no right to
  give), and still saves as the person's own user, so the Task's history names them.
- **The jobs** are the visits whose Contractor is any of the person's contractors: everyone at a company sees all its jobs, since the office gives a job to the company and the company decides who
  goes. A person in two companies has one list, each card naming its company, and a Company filter above the tabs (`company` of the calls; in the address).
- **What the contractor sees.** The job, the time, the customer's name, phone (**Call**) and address (**Navigate**), the unit, the problem and the claim's parts (no billing: whether a part is
  covered is not shown). Customer name, phone and address are left out once the job is finished or cancelled; the job stays in Done with its number and date. A finished job waits for the
  office's review and shows **Waiting for review** until the office approves it (then it is Completed). A job the office sent back is open again, with the office's note above it. A job the office took away, however the company got it, is in Done as **Cancelled** with only its number and model: the company has
  an Accepted Assignment Offer for it (an Accept, or a Contractor set on the visit's form, which records one, `offers.record_booking`), and the Task's Contractor
  is now another or none. One query reads it, by the offers' contractor. A site with bookings, or the "New contractor offer" Notification, from before this change needs a one-time
  update by hand (see [contractors](contractors.md)): no migration code is shipped. Contractor pay comes from the Purchase Order that its Accept makes ([contractors](contractors.md#the-purchase-order)), not from a Timesheet; the contractor reads it in
  [Purchase Orders and Invoices](#a-contractors-purchase-orders-and-invoices). The job screen keeps hiding the customer once the job is finished; the order and the invoice name the customer and the unit of their job, since that is how the contractor matches the money to the work.
- **Offers** (`service/contractors/offer_portal.py`). The first tab, for a contractor user only (`?tab=offers`; anyone else's address opens Today). It lists the open offers
  of the person's companies, the soonest reply first (`my_offers`; Offered and before the reply time, so an answered, expired or withdrawn offer leaves the tab). Each shows the job
  as the offer email does before an Accept, with no customer name, phone or address: its title, the model and postal code, the problem, the planned day, the **pay estimate** (the contractor's
  labor pricing on its Price List for the hours the offer estimates, [contractors](contractors.md#service-contractors)) and when to answer. **Accept** asks once more, since it is a promise: "Accept this job?
  Please visit by <day>." (the day the office wants the visit by, the job's planned end, else its planned start; left out when the job has none) with the pay estimate; **Yes, accept the job** sends it, and
  the job opens. **Decline** may give a reason (Too far, Too busy, No skill, Price, Other) and a note, both optional, kept in the offer's Note (`answer_offer`). Both go through `offers.answer`,
  the path of the signed links and the office's buttons, after the same checks on the person's contractors as every call here: another company's offer, an offer that is not there, a disabled
  Supplier, a removed Portal User and a Customer all get a refusal. A contractor user has no right on Assignment Offer, and none is given; the calls read it with the check skipped, after the
  Supplier check. The office hears of the answer in the visit's timeline; a company can add an ERPNext Notification on Assignment Offer for a bell or an email ([contractors](contractors.md#service-contractors)).
- **The day of the visit** (`portal.plan_visit`). After an Accept, the Details tab of the job has a **Visit day**: the contractor picks the day (today or later) and saves it as the Task's Expected Start Date, so the
  office sees it on the Task. A planned end before that day is cleared, since the Task refuses an end before its start. Once the job is finished, there is no day to pick.
- **Finish** (`portal.finish_visit`). *Result* Done (Fully Completed) or Needs another visit (Partially Completed); *Work done*; *Hours on site* (Task `contractor_hours`: more than 0, at most 24, in
  steps of 0.25); on the Parts tab a tick *Installed* for each of the claim's rows that is this job's (the claim's Warranty Claim Part `installed`, written straight to the row; the office alone adds rows);
  *Other parts used* (Task `other_parts_used`); the customer's *name and signature*, or *Customer not present* (Task `customer_not_present`) with a reason (`not_present_reason`); and *Photos*. The rules
  are `service/contractors/finish_rules.py`, and `lib/finish.js` says what is missing before the call. The call does not Complete the Task: it leaves it Pending Review, for the office to approve or send back
  ([Result review](contractors.md)); the approval closes the claim and its Issue. A job waiting for review is locked: Finish, a photo and a delete of a photo are refused. A job sent back opens with its earlier result in
  the form, and keeps the customer's signature.
- **Hours.** The hours field is on by default. A company that pays a flat rate hides it with one line in its app's `hooks.py`, `hub_erp_hide_contractor_hours = True` (see
  [Company hooks](../company-hooks.md)): the form then has no hours field, and the call neither asks for hours nor writes them.
- **Photos** (`portal.upload_photo`, `delete_photo`). A picture is a JPEG, a PNG or a HEIC (read from the file's first bytes, with a matching extension), at most 10 MB, at most 10 on a job. It is a
  private File of the [kind](../typed-attachments.md) "Photo" attached to the Task. The person who added a photo may delete it until the job is finished. A contractor user may not open a private file,
  so the screen lists the photos by name, with no picture.
- **Limits.** Frappe's default rate limits only. There is no print button on a job; an order and an invoice have a PDF (below).

## A contractor's Purchase Orders and Invoices

A contractor user sees their own money next to their jobs, read only: nothing here makes or changes a Purchase Order, an invoice or a payment. A technician has none of it: the calls refuse them
(the same "Field Service is for field staff and contractors" refusal as every contractor call, `contractor_user.check_contractor`), and the page sends them to the job list if they type the address.
The calls are `service/contractors/money.py` (`my_orders`, `my_invoices`, `invoice_totals`, `get_invoice`); the screens are `OrdersPage.vue`, `InvoicesPage.vue`, `InvoiceScreen.vue` and
`PagedRows.vue` in `frontend/src/pages/field_service/components/`.

- **Where.** A contractor user has a row of tabs at the top of the page: **Jobs, Purchase Orders, Invoices** (`/field-service`, `/field-service/orders`, `/field-service/invoices`, `/field-service/invoices/<invoice>`), on every screen size; the day tabs (Offers,
  Today, Earlier, Later, No day planned, Done) are a second row under it, on Jobs. The row is not on a job or an invoice, which have a Back link instead. A technician has no such row. ERPNext's own Purchase Orders and Purchase Invoices pages and
  their portal menu rows stay (see Menu above), so a contractor reaches the orders in two places: this is a decision still open for the office (either these screens get their own portal rows, or Field Service drops them and contractors use ERPNext's
  own rows).
- **Purchase Orders** (`my_orders`): the submitted orders of the person's contractors, the newest first, in the tabs **To bill** (ERPNext's status To Receive and Bill or To Bill, so a Closed or On Hold order is not listed there) and **Billed**. A row has the order's number, the job (customer and unit),
  the visit day, the amount, how much is billed, and a **PDF**. A draft and a cancelled order are not listed.
- **Invoices** (`my_invoices`, `invoice_totals`): the submitted invoices, the newest first, in the tabs **Not paid** (money owed), **Paid** and **All**. Above them three totals: what is **Not paid**, what is **Overdue**
  (owed and past its due date) and what was **Paid in the last 30 days**. A row has the invoice (a link), the job, the invoice date, the due date, the amount, the status, when and by which check it was paid, and a **PDF**. **A draft invoice
  is not listed** (nor a cancelled one), and an invoice of no job shows the job as "-". The page for one invoice (`get_invoice`) has the lines, a job card (the job's number, customer and unit, and its Purchase Order), a payment card
  (the day, the check no., the amount of the payment and the other invoices the same payment pays) and **Download PDF**.
- **Both lists** are the shared virtual list ([the frappe-ui pages](../frappe-ui-pages.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)): 20 rows a page, the next page asked for before the end of the list. One search
  box finds an order or invoice by its number or by its job (the job's number, customer, serial no or claim). The tab and the search are in the address.
- **The job** of an order is found by its Assignment Offer (`reference_name` is the visit, `purchase_order` the order), and the job of an invoice through its order's lines: PR 4 added no field for the visit on either
  document. A job the office took from the contractor shows its number and model, and no customer, and a search finds it only by its number.
- **The PDF** is Frappe's print view, `/printview?doctype=...&name=...`, with no format named: it prints in the default print format of the document type (Customize Form / Print Format Builder, which the company already sets in
  ERPNext), else Standard. There is no setting for it. The print view asks ERPNext's own rule whether the person may read the document.
- **Who may read what** is ERPNext's own portal rule, not a rule of Hub Core: `get_parents_for_user("Supplier")` names the Suppliers whose Portal Users hold the person (the lists keep those that are the person's
  contractors), and one invoice must also pass `frappe.has_website_permission` (ERPNext's hook for Purchase Invoice) and be submitted. Another company's invoice, a draft, and one that is not there all get the same refusal,
  "This invoice is not yours." ERPNext's own list (`get_transaction_list`) is not called: it sets the docstatus filter itself, so it lists drafts and cannot page a filtered list, and it returns only the fields of its own row.
- **Paid on and the check no.** ERPNext has no portal rule for payments: **Payment Entry has no `has_website_permission`**, so a Supplier user cannot read one. `money.payments_of` is the one narrow read: the submitted Payment
  Entries (type Pay) that reference an invoice of the person's contractors, with the date, the reference no. (the check no.) and the amount, read by the code without the person's right. It is
  asked only for invoices the person may read (it checks again whatever it is given), and the other invoices a payment pays are named only when the person may read them too. A payment made with a **Journal Entry** is not
  read, so such an invoice shows only "Paid", and the total "Paid in the last 30 days" leaves it out.
- **Upgrade risk.** `get_parents_for_user` and `has_website_permission` are ERPNext internals, not a promised API: an ERPNext update may rename them or change what they return. Every call to them is in `money.py`, so a break is
  in one file, and each ERPNext update needs a live test as a Supplier portal user (open the lists, open an invoice, open the PDF). ERPNext's own rule asks for the role Supplier, which ERPNext gives a person when they are added to a Supplier's Portal Users. ERPNext still
  lets a Supplier make a draft invoice from its order on `/purchase-orders` (`make_purchase_invoice_from_portal`); the guard of [the invoice](contractors.md#the-purchase-invoice) stays.

**Build.** See [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend).

**Checking it.** `service/__tests__/test_phone_visit.py`, `test_field_service.py`, `test_field_service_page.py` and `test_remove_my_visits.py` check the logic with Frappe mocked, and `frontend/src/**/*.test.js` the screens.
For a contractor user, `service/contractors/__tests__/test_contractor_user.py` (who is one), `test_offer_portal.py` (the Offers calls: a contractor with their own offer, another company's, and a person with no contractor), `test_portal.py` (each call as a person with no contractor, as a contractor with another company's job, and with their own; the
lists, the hidden customer, the job taken away, Finish and the photos on a small fake database) and `test_finish_rules.py` (hours, signature, photo kinds) check the logic with Frappe mocked, and
`components/OfferList.test.js`, `components/ContractorJob.test.js`, `lib/finish.test.js` and the other tests of the screens check the page. For the money screens,
`service/contractors/__tests__/test_money.py` (the four calls on a small fake database: own Supplier only, drafts hidden, an invoice of no job, the payment read limited to readable invoices, a person with no contractor refused) and
`OrdersPage.test.js`, `InvoicesPage.test.js`, `InvoiceScreen.test.js`, `lib/money.test.js` and `main.test.js` (the row of tabs) check them; ERPNext's own functions are faked there, and the real ones
run in the release prod-copy test. They do not run on a site. `service/contractors/__tests__/test_live_contractor_sign_in.py` does: a website user with no Supplier, a contractor user and a supplier user of no contractor sign in through `/api/method/login` and land on Frappe's own page (`/me` for the first, `/portal` for the other two); then each opens `/field-service`: the contractor gets the page, the other two a 403 with the office's sentence, and a signed-out visitor goes to the login page: `bench --site erp run-tests --module hub_erp.service.contractors.__tests__.test_live_contractor_sign_in`. Portal Settings and the upload of a photo are checked by hand on a real site.
`service/__tests__/test_live_phone_visit.py` checks the calls on a test site as a person with only the Technician roles: who may open the page, the list and
its groups, the visit, the refusals, the timer's Timesheet row and its billable default, and a completed visit that closes the claim and
resolves the Issue: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_phone_visit`.
