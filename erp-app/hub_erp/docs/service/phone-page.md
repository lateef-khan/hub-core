# Service: the phone page

The technician's page for a phone: "My visits" (today's list) and "One visit" (Call, Navigate, the unit, the problem, the parts, a
timer, the signature and one Complete visit button). It is a Desk Page, `/desk/my-visits` and `/desk/my-visits/<task>`, so it sits inside
Desk's own frame and head, and it has no data of its own. It reads and writes the Task's fields with the signed-in person's rights, so the
claim and its Issue close by the hooks of [The visit](visit.md).

- **The look.** Built with **frappe-ui** (Button, Badge, Alert, TextInput, Textarea, TabButtons, Skeleton), in Desk's Espresso tokens; the
  setup is shared with the other frappe-ui pages (see [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend)).
- **List** (`phone_visit.my_visits`): the open Tasks that serve a Warranty Claim or a Maintenance Schedule row and are assigned to the
  caller (ERPNext's ToDo), in groups: Today, Earlier, Later, No day planned. Each card has the time window (only the day when the start
  is midnight with no end, as a Maintenance Schedule's visit is), the customer, the address on one line, the unit, and a chip for each component of the unit's coverage on the claim's Issue Date (what the claim says; a visit with no claim has no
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
- **Menu.** A row "My visits" in Quality, Maintenance, beside RMA (see [Where the screens are](../screens.md#where-the-screens-are)).

**Build.** See [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend).

**Checking it.** `service/__tests__/test_phone_visit.py` checks the logic with Frappe mocked, and `frontend/src/**/*.test.js` the screens.
`service/__tests__/test_live_phone_visit.py` checks the calls on a test site as a person with only the Technician roles: the list and
its groups, the visit, the refusals, the timer's Timesheet row and its billable default, and a completed visit that closes the claim and
resolves the Issue: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_phone_visit`.
