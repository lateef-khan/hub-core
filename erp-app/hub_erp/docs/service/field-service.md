# Service: Field Service

Field Service is the technician's page: the jobs assigned to them ("Jobs", with Today, Earlier, Later, No day planned and Done), and "One job"
(Call, Navigate, the unit, the problem, the parts, a timer, the signature and one Complete job button). It is a website page,
`/field-service` and `/field-service/<job>` (`www/field-service.html` and `.py`, and a `website_route_rules` row), with no Desk frame, and it
has no data of its own. It reads and writes the Task's fields with the signed-in person's rights, so the claim and its Issue close by the
hooks of [The visit](visit.md). The page says "job"; ERPNext keeps "visit" and the Task (see the glossary's Field service group, and
[ADR 0018](../../../../docs/adr/0018-field-service-is-one-website-page-for-staff-and-contractors.md)). It replaces the Desk page "My visits".

- **Who.** Anyone who may read a Task opens the page, and the app drawer shows its tile ("Field Service", `add_to_apps_screen` with
  `service/field_service.has_app_permission`) to the same people. A guest goes to the login page and back to the job they asked for. A
  signed-in person who may not read a Task gets Frappe's own "Not Permitted" page. There is one list for everyone, the jobs assigned to the
  person: office staff who want every job use ERPNext's Task list, and assigning stays there too.
- **The look.** Built with **frappe-ui** (DesktopShell and Sidebar on a computer; MobileShell and MobileNav on a phone, with the day tabs in
  the bottom bar; Button, Badge, Alert, TextInput, Textarea, TabButtons, Skeleton, Dropdown), with the frappe-ui setup shared with the other pages (see
  [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)). No colour is written by the page. It follows the staff
  screen's theme: the user's Desk Theme (Light, Dark or Automatic, on the User) is put on `<html data-theme>` the way Desk does, and
  frappe-ui's colours follow it. The brand button at the top of the sidebar shows the company's logo and name (Website Settings, which
  `branding/apply_brand.py` sets) and the person's name.
- **The user menu** (the brand button): **Apps** (the staff screen, "ERP", first, then the other apps of `frappe.apps.get_apps`, which
  hub_erp's `get_branded_apps` brands), **Theme** (Light, Dark, Automatic: it changes the page at once and the user's Desk Theme through
  Frappe's `switch_theme`), and **Log out**. A person who is not a desk user has only Log out, as Frappe Helpdesk's customers do.
- **List** (`phone_visit.my_visits`): the open Tasks that serve a Warranty Claim or a Maintenance Schedule row and are assigned to the
  caller (ERPNext's Assign To, a ToDo), in the tabs Today, Earlier, Later and No day planned. Each card has the time window (only the day when the start
  is midnight with no end, as a Maintenance Schedule's visit is), the customer, the address on one line, the unit, and a chip for each component of the unit's coverage on the claim's Issue Date (what the claim says; a visit with no claim has no
  chip). A tap opens the job; the link is a real address, so a long press opens it in a tab. The one search box (customer, serial or claim) is
  `search` of the call; the tab and the search are in the address.
- **Done** (`phone_visit.done_visits`): every finished job assigned to the caller, the last one completed first (the Task's Completed On), 20 at a time: the next page
  loads when the end of the list comes into view (a "Load more" button where the browser cannot watch that). Read-only.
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
- **Rights.** The calls use the caller's rights: they need read on the Task to list or open a job, write to start or complete it, and
  create on Timesheet to log time. The customer's phone and the address come from `customer_summary.contact_of` and the Address, and
  are left out when the caller may not read them (the page then says so).
- **Role Profile "Technician"** (made once, with the Service Agent; the company edits or deletes it): Maintenance User, Projects User
  and Stock User. Projects User works Tasks and Timesheets, Maintenance User reads the claim, the Address and the Contact, and Stock User
  reads the Customer and the Serial No. A site that already made the Service Desk gets the profile on its next migrate.
- **Entry.** The app drawer's tile. There is no sidebar row or workspace list for it in ERPNext: the patch `service/patches/remove_my_visits.py` deletes the old Page `my-visits`, its Quality sidebar row and the Service Desk's "My visits" quick list, and an old `/desk/my-visits` link goes nowhere.

**Build.** See [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend).

**Checking it.** `service/__tests__/test_phone_visit.py`, `test_field_service.py`, `test_field_service_page.py` and `test_remove_my_visits.py` check the logic with Frappe mocked, and `frontend/src/**/*.test.js` the screens.
`service/__tests__/test_live_phone_visit.py` checks the calls on a test site as a person with only the Technician roles: who may open the page, the list and
its groups, the visit, the refusals, the timer's Timesheet row and its billable default, and a completed visit that closes the claim and
resolves the Issue: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_phone_visit`.
