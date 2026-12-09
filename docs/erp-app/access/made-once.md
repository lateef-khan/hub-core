# Read at once, or made once


A row read at once (`field_service`, `supplier_money`, `warranty_approver`) follows a row change at the next request.

A row that feeds a record Hub Core makes once (`service_desk`, `service_desk_home`, `claim_reviewers`,
`visit_reviewers`, `draft_po_recipients`) is read only when the record is made. The record is then the site's: staff change it in Desk (the
Workspace, the Workflow, the Notification), and no migrate puts it back. So a row change after that does not reach a site
that has the record. The code is the record of what a new site gets; to bring an existing site in line, run a script of
your own against that site once. Hub Core ships no migration code for it.

A made-once record is not made while hub_erp installs. The company app needs hub_erp (`required_apps`), so it installs
after hub_erp, and its rows are not there yet. Site setup (`hub_erp.site_setup.run.run`), which
the company's `site.sh` runs after every app is installed, makes them: the Notification, the review Workflows and the
Service Desk Workspace. So the agent's drafts wait for a person from the start. A later migrate makes one that is still
missing, and never changes one that is there.

`override_readers` is read on each migrate, but writes only what is missing (a right not given yet). A role taken out of
the row keeps what it got.
