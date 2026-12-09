# Service: the front door

The first screen of the service side, and what a person types to find a customer. It is data and setup code: no logic
beyond one `validate` hook. `service.desk.apply.apply_service_desk` runs on every install and migrate, and in site setup
(`site_setup/run.py`); a second run changes nothing. The links and the search flags are made on install. The Service
Desk Workspace and its home page are not: they read the company app's [role choices](../access/index.md#role-choices), which
install after hub_erp, so site setup or a migrate makes them, once every app is installed.

**The Service Desk.** A public Workspace, `Service Desk`, with five Number Cards (Open cases, Past SLA, Open claims, Visits
to do, and Agent drafts to review, the claims in Proposed that the AI agent made and no person has taken), nine shortcuts
(Find a customer, New case, Warranty claims, Visit calendar, Installed base, Plans to finish, Visits that need a
person, Results to review, RMAs) and one quick list (My open cases: the ones assigned to the signed-in user). The roles of the `service_desk` row of the [role choices](../access/index.md#role-choices) see it
(default `Support Team` and `Maintenance User`), and it is the Home Page of each role of the `service_desk_home` row that has none
(default `Support Team`), so a person with that role lands on it after sign-in, with a password or with
the email link (the framework sends the link's sign-in to the first app's home; `front_door/sign_in_link.py` sends a desk user
whose role has a home page there). Opening `/login` when already signed in goes to the first app's home.
**Plans to finish** shows how many draft Warranty
Coverages have no unit (a plan sold with no unit, or with more than one; see [Drafts](warranty-coverage.md))
and opens that list, so a person adds the unit and submits each one. A site that made the Workspace before it came gets
the shortcut, after Installed base, on its next migrate (`patches/add_plans_to_finish_shortcut.py`). **Visits that need a
person** counts the visits an assignment rule could not give to a contractor by itself (see [Offers](contractors/offers.md))
and opens that list. **Results to review** counts and opens the contractor jobs that wait for the office's review (see
[Result review](contractors/result-review.md)).
It is the Workspace of Quality
Management, not Hub ERP: the framework opens a Workspace inside the sidebar of its module, and Hub ERP has none, so a Hub ERP
Workspace would open under Accounts. Its Number Cards are of Hub ERP. A row for it sits at the top of the Quality sidebar,
and Issue and Task are rows beside Warranty Claim (see [Where the screens are](../screens.md#where-the-screens-are)). A company with the module map
`hub_erp_module_access` lists Quality Management for the service roles, or they do not see it.

**Roles and rights are the company's.** Hub Core makes no Role Profile and gives no extra right to an ERP role. The ERP
spreads the service work over four roles, and each gives its record to a different one: `Support Team` works Issues, `Maintenance User`
works Warranty Claims, `Projects User` works Tasks (the visits) and `Stock User` reads Serial Nos. A company app makes the Role Profiles
it wants and grants the rights its screens need; [Rights by screen](rights-by-screen.md) lists them, for example the right to read
Support Settings that the Issue form needs, and the right to create a Serial No or a Customer. An earlier version made the Role Profiles
"Service Agent", "Technician" and "Service Manager" and gave Support Team rights on Support Settings and Serial No; a site that has them
keeps them as data, and Hub Core no longer reads the site defaults it set (`hub_erp_service_desk_made` still holds that the Workspace
was made). The Workspace and its cards are made once, so a company that edits or deletes them is not put back, and a later change of the
`service_desk` row does not reach a site that has the Workspace.

**A new Issue opens in its full form** (`service/desk/issue_form.py`). The ERP marks Issue "Quick Entry", and Desk's quick entry asks only
for the Subject, so a case made from a unit or from the Customer form's summary hid its customer and unit. Quick Entry is turned off with a Property
Setter, as Customize Form does. A site with its own Property Setter for it is left alone. It is done once (the site default
`hub_erp_issue_full_form_made`), so a company that turns Quick Entry on again in Customize Form keeps it on.

**Connections.** Customer and Serial No get a "Service" group, as Customize Form's Connections tab would add it: on a
Customer, its Serial Nos, RMAs, Tasks and Warranty Coverages; on a Serial No, its Issues, Warranty Claims, Tasks, Warranty
Coverages and RMAs (an RMA holds a unit in its `items` table). A link that is missing comes back on the next migrate.

**Search.** Ctrl+K reads the fields marked "in global search" of the DocTypes in Global Search Settings. `service/desk/search.py`
marks Serial No `customer`, RMA `customer` and `customer_name`, Warranty Claim `serial_no` and Contact Phone `phone`, puts the number of an RMA and
of a Warranty Claim in the index (`show_name_in_global_search`), and adds those two DocTypes to Global Search Settings (the hook
`global_search_doctypes` adds them on a new site). Each is a Property Setter made once, so a company that clears one in
Customize Form keeps it cleared. The index is filled as documents are saved, so the run that makes a setter rebuilds that DocType's
entries.

Every phone number is stored in one form (`+1-5125550142`, [Phone numbers](../phone.md)), so Ctrl+K finds a number by its digits (`5125550142`) and by
their start (`512555`), and not by its end (`0142`). A Customer's `mobile_no` is in Global Search already. A Contact's numbers are the rows of its phone
table, so `service/desk/search.py` flags Contact Phone `phone` (a Property Setter, made once, like the others), puts Contact in Global Search Settings
and rebuilds its entries: the framework puts each row of a flagged child field into its Contact's entry, so every number of a contact finds it, not only the primary one.

**Checking it on a site.** `service/desk/__tests__/test_live_front_door.py`: start a test site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`), then
`bench --site erp run-tests --module hub_erp.service.desk.__tests__.test_live_front_door`.
