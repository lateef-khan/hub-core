# Field Service is one website page for staff and contractors

Field Service is one website page of the ERP app, `/field-service`, built with frappe-ui. A Technician (a staff user) and, later, a Contractor (a website user on a Supplier) open the same page and see the Jobs they may. It is not a Desk Page, and it is not a second app.

A Desk Page cannot be opened by a website user, and a Contractor must never be given Desk. Two apps, one for staff and one for Contractors, would make every fix twice. One website page decides who may open it in Python, calls the same whitelisted methods with each person's own rights, and follows the staff screen's theme (the user's own Light, Dark or Automatic setting) and the company's logo and name, so a company's look reaches it without any colour of its own.

The Desk page "My visits" is removed with no redirect. Assigning and managing Jobs stay in ERPNext's own Task list; Field Service has no Unassigned tab and no "all jobs" view.
