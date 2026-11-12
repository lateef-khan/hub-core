# Service: the front door

The first screen of the service side, and what a person types to find a customer. It is data and setup code: no logic
beyond one `validate` hook. `service.desk.apply.apply_service_desk` makes it on every install and migrate; a second run
changes nothing.

**The Service Desk.** A public Workspace, `Service Desk`, with five Number Cards (Open cases, Past SLA, Open claims, Visits
to do, and Agent drafts to review, the claims in Proposed that the AI agent made and no person has taken), nine shortcuts
(Find a customer, New case, Warranty claims, Visit calendar, Installed base, Plans to finish, Visits that need a
person, Results to review, RMAs) and one quick list (My open cases: the ones assigned to the signed-in user). The roles `Support Team` and `Maintenance User` see it, and it is the
Home Page of the role `Support Team`, so a person with that role lands on it after sign-in, with a password or with
the email link (Frappe sends the link's sign-in to the first app's home; `front_door/sign_in_link.py` sends a desk user
whose role has a home page there instead). Opening `/login` when already signed in still goes to the first app's home.
**Plans to finish** shows how many draft Warranty
Coverages have no unit (a plan sold with no unit, or with more than one; see [Drafts](warranty-coverage.md))
and opens that list, so a person adds the unit and submits each one. A site that made the Workspace before it came gets
the shortcut, after Installed base, on its next migrate (`patches/add_plans_to_finish_shortcut.py`). **Visits that need a
person** counts the visits an assignment rule could not give to a contractor by itself (see [Offers](contractors.md))
and opens that list. **Results to review** counts and opens the contractor jobs that wait for the office's review (see
[Result review](contractors.md)).
It is the Workspace of Quality
Management, not Hub ERP: Frappe opens a Workspace inside the sidebar of its module, and Hub ERP has none, so a Hub ERP
Workspace would open under Accounts. Its Number Cards are of Hub ERP. A row for it sits at the top of the Quality sidebar,
and Issue and Task are rows beside Warranty Claim (see [Where the screens are](../screens.md#where-the-screens-are)). A company with the module map
`hub_erp_module_access` lists Quality Management for the service roles, or they do not see it.

**The Role Profile "Service Agent".** Support Team, Maintenance User, Projects User and Stock User: ERPNext gives Issue,
Warranty Claim, Task and Serial No to four different roles, and a user with only some of them is refused when they make a
claim. The Workspace, its cards and the profile are made once (the site default `hub_erp_service_desk_made`), so a company
that edits or deletes them is not put back. Roles are the company's (ADR 0011).

**The Role Profile "Service Manager".** The Service Agent's four roles and Maintenance Manager, the default Warranty Approver Role
(see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)): the person who may give a line under the warranty that the coverage does not cover. Maintenance
Manager is ERPNext's role for Warranty Claims and visits and gives no right on manufacturing. Made once like the others (the site
default `hub_erp_service_manager_profile_made`); a site that made the other profiles before gets it on its next migrate.

**What Support Team lacks in ERPNext** (`service/desk/rights.py`). ERPNext gives the role no right on these, so the Service Agent
(Support Team, Maintenance User, Projects User, Stock User) could not do the whole of a call. Each is a Custom DocPerm row:

| DocType | Support Team gets | Why |
|---|---|---|
| Support Settings | read | ERPNext's Issue form reads two of its fields as it opens and only System Manager may read it, so every Issue showed "No permission for Support Settings" |
| Serial No | read, write, create | ERPNext lets only Stock Manager and Item Manager make one, so the person who takes the call could not register the customer's unit |
| Customer | read, write, create | ERPNext lets only Sales User and Sales Master Manager make one, so the Customer list had no Add Customer button for service staff |
| Customer Group | read | The Customer form's Link field lists only what the user may read |
| Territory | read | The same |

Address and Contact need no row: Frappe gives both to the role `All` (read, write and create), so a Service Agent makes an address and
a contact for a customer already. Delete, submit and the accounting rights are not given, and Sales roles do not change.

Each DocType has its own marker (a site default, `hub_erp_support_team_rights_<doctype>_made`), set when its rights were given, so a
company that takes a right away in Role Permissions Manager keeps it taken away. A DocType added to the list later therefore reaches a
site that ran an earlier version on its next migrate: the first version had one marker, `hub_erp_support_team_rights_made`, for Support
Settings and Serial No, and a site that holds it is taken to have those two and gets the other three. A right is never taken away. As with
the agent's rows, these DocTypes then follow their Custom DocPerm rows, not the standard rows an ERPNext update brings.

**A new Issue opens in its full form** (`service/desk/issue_form.py`). ERPNext marks Issue "Quick Entry", and Desk's quick entry asks only
for the Subject, so a case made from a unit or from the Customer form's summary hid its customer and unit. Quick Entry is turned off with a Property
Setter, as Customize Form does it. A site with its own Property Setter for it is left alone. It is done once (the site default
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
their start (`512555`), and not by its end (`0142`). A Customer's `mobile_no` is in Global Search already (ERPNext). A Contact's numbers are the rows of its phone
table, so `service/desk/search.py` also flags Contact Phone `phone` (a Property Setter, made once, like the others), puts Contact in Global Search Settings
and rebuilds its entries: Frappe puts each row of a flagged child field into its Contact's entry, so every number of a contact finds it, not only the primary one.

**Checking it on a site.** `service/desk/__tests__/test_live_front_door.py`: start a test site
(`erp-app/test-site/test-site.sh start <name> erp-app/hub_erp`), then
`bench --site erp run-tests --module hub_erp.service.desk.__tests__.test_live_front_door`.
