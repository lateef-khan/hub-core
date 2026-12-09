# Service: rights by screen

Hub Core does not choose a company's roles. It makes no Role Profile and gives no extra right to an ERP role such as
`Support Team`, `Maintenance User`, `Projects User` or `Stock User`: which people hold which roles, and what each role may do, is the
company's choice. Where a screen itself names a role (who sees the Service Desk, who opens Field Service, who reads the Coverage
Override), the role is a row of the [role choices](../access/index.md#role-choices) table: the roles below are Hub Core's defaults, and a
company app names its own through `hub_erp_role_choices`. A company app (see [Company hooks](../company-hooks.md)) makes its Role Profiles and its rights, as Role Permissions
Manager makes them (a Custom DocPerm row), from this list. A site that already has a Role Profile or a right made by an earlier
version keeps it: it is data, and Hub Core does not delete it.

Every screen reads with the signed-in person's own rights (`frappe.get_list`, `has_permission`). A part the person may not read is
left out, and the screen says so rather than show a false zero. The list below says what a person needs for each screen, on top of
what the ERP gives its own roles. "the ERP gives it to" is the standard framework/ERP rows at the time of writing; check a site's
Role Permissions Manager before relying on it.

| Screen or action | The person needs | the ERP gives it to | Left for a company to grant |
| --- | --- | --- | --- |
| The Service Desk Workspace | A role in the Workspace's roles (the `service_desk` row; default `Support Team`, `Maintenance User`) | Both defaults are the ERP roles | Which people hold them |
| The case screen: an Issue form ([front door](front-door.md)) | Read on Issue; read on **Support Settings** (the form reads two of its fields as it opens, so without the right every Issue shows "No permission for Support Settings") | Issue: Support Team. Support Settings: System Manager only | Support Settings read |
| The case screen's summary of the customer ([case screen](case-screen.md)) | Read on Customer, Serial No, Warranty Claim, RMA and Task, for the part each one fills | Customer and Serial No: Stock User. Warranty Claim: Maintenance User. Task: Projects User | Whichever read a role lacks |
| **Register a serial** and the registration's coverage ([pickers](pickers/register-serial.md)) | Create on **Serial No** and create on Warranty Coverage | Serial No: Stock Manager and Item Manager. Warranty Coverage: Hub Core's own rows give Support Team, Stock Manager, Sales Manager and System Manager create | Serial No create (read, write and create) for the service staff |
| Transfer to New Owner, Void Warranty ([warranty coverage](warranty-coverage.md)) | Write on Serial No; cancel on Warranty Coverage; create on Warranty Coverage for a transfer | Serial No write: Stock Manager, Item Manager. Warranty Coverage: Hub Core's own rows give Support Team, Stock Manager, Sales Manager and System Manager the cancel and create | Serial No write for the service staff |
| **Making a customer** (Customer list, Add Customer) | Create on **Customer**; read on **Customer Group** and **Territory** to pick them in the form | Customer: Sales User and Sales Master Manager. Customer Group and Territory: Sales User and others | Customer read, write and create; Customer Group and Territory read |
| Giving a customer an address and a contact (Address & Contact tab) | Create on Address and on Contact | The role `All` has read, write and create on both | Nothing |
| A Warranty Claim ([claims](parts-and-billing.md)) | Create and write on Warranty Claim | Maintenance User | Nothing |
| The claim's Coverage Override ([warranty gate](warranty-gate.md)) | Read on its fields, write for the approver | Hub Core gives read to the roles of the `override_readers` row (default `Maintenance User`), and read and write to the Warranty Approver Role of Support Settings (empty: the `warranty_approver` row, default `Maintenance Manager`) | Which people hold the approver role |
| RMA ([RMA](rma.md)) | Read on RMA and RMA Type; create and write on RMA | The DocType's own rows: Stock User, Sales User, Maintenance User, Support Team read | Nothing |
| Field Service ([field service](field-service.md)) | A role of the `field_service` row (default `Projects User`) for its menu row and Portal tile; read on Task to list a job, write to start or complete it, create on Timesheet; read on Warranty Claim, Address, Contact, Customer and Serial No for what the job shows | Projects User (Task, Timesheet), Maintenance User (Warranty Claim, Address, Contact), Stock User (Customer, Serial No) | Nothing |

A company that wants to stop service staff from changing parts of a record (for example the tax, price list, credit limit or payment
terms of a Customer) does it with Perm Levels on those fields, in its own app.
