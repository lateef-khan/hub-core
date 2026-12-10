# The role choices table

| Key | Default | Used by | When a row change reaches a site |
| --- | --- | --- | --- |
| `service_desk` | Support Team, Maintenance User | The roles that see the Service Desk Workspace (`service/desk/workspace.py`) | Made once: only when the site has no Service Desk Workspace yet |
| `service_desk_home` | Support Team | Each role gets the Service Desk as its home page, when it has no home page (`service/desk/workspace.py`) | Made once, with the Service Desk Workspace (the site default `hub_erp_service_desk_made`), only for a role with no home page |
| `claim_reviewers` | Maintenance User, Support Team | The roles that edit and accept a Warranty Claim in the "Warranty Claim Review" Workflow (`service/review/workflows.py`) | Made once: only when Warranty Claim has no Workflow yet |
| `visit_reviewers` | Projects User | The same, for a Task in the "Task Review" Workflow | Made once: only when Task has no Workflow yet |
| `override_readers` | Maintenance User | The roles that read a claim's Coverage Override fields (`access/override_rights.py`) | Each migrate, once for each role (the site default `hub_erp_override_rights_granted`). A right once given stays |
| `warranty_approver` | Maintenance Manager | The role that may override the coverage on a claim, while Support Settings' **Warranty Approver Role** is empty (`service/settings.py`). One role only | At once. The setting wins when it is set |
| `draft_po_recipients` | Purchase User | The recipients of the "Draft Purchase Orders Ready" Notification (`purchasing/reminder_notification.py`) | Made once (the site default `hub_erp_draft_po_notification_made`) |
| `field_service` | Projects User | Who gets the portal menu's "Field Service" row and the app drawer's Portal tile (`service/field_service.py`). A contractor user gets them through the role Supplier, which is not a choice | At once |
| `supplier_money` | Supplier | The role of the Purchase Orders and Purchase Invoices portal rows. Whoever holds it gets Hub Core's Vue pages on those two rows (`service/contractors/money_viewer.py`) | At once |
