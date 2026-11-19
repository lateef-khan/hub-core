# Role choices

Which ERPNext role works the Service Desk, reviews the AI agent's drafts or opens Field Service is the company's choice, not
Hub Core's. Hub Core still needs a role name for each of these, so it keeps them in one table, `hub_erp/access/choices.py`.
Each row is a `RoleChoice` (`hub_erp/access/types/role_choice.py`): a key, and the roles that screen or action uses. The
company app replaces a row through one hook, `hub_erp_role_choices`.

Each default is the role name Hub Core's code used before the table, so a site with no company row works as before.

| Key | Default | Used by | When a row change reaches a site |
| --- | --- | --- | --- |
| `service_desk` | Support Team, Maintenance User | The roles that see the Service Desk Workspace (`service/desk/workspace.py`) | Made once: only when the site has no Service Desk Workspace yet |
| `service_desk_home` | Support Team | Each role gets the Service Desk as its home page, when it has no home page (`service/desk/workspace.py`) | Made once, with the Service Desk Workspace (the site default `hub_erp_service_desk_made`), only for a role with no home page |
| `claim_reviewers` | Maintenance User, Support Team | The roles that edit and accept a Warranty Claim in the "Warranty Claim Review" Workflow (`access/agent/workflows.py`) | Made once: only when Warranty Claim has no Workflow yet |
| `visit_reviewers` | Projects User | The same, for a Task in the "Task Review" Workflow | Made once: only when Task has no Workflow yet |
| `override_readers` | Maintenance User | The roles that read a claim's Coverage Override fields (`access/override_rights.py`). The Hub Agent role reads them too; it is Hub Core's own and not in the row | Each migrate, once for each role (the site default `hub_erp_override_rights_granted`). A right once given stays |
| `warranty_approver` | Maintenance Manager | The role that may override the coverage on a claim, while Support Settings' **Warranty Approver Role** is empty (`service/settings.py`). One role only | At once. The setting wins when it is set |
| `draft_po_recipients` | Purchase User | The recipients of the "Draft Purchase Orders Ready" Notification (`purchasing/reminder_notification.py`) | Made once (the site default `hub_erp_draft_po_notification_made`) |
| `field_service` | Projects User | Who gets the portal menu's "Field Service" row and the app drawer's Portal tile (`service/field_service.py`). A contractor user gets them through the role Supplier, which is not a choice | At once |
| `supplier_money` | Supplier | The role of ERPNext's Purchase Orders and Purchase Invoices portal rows. Whoever holds it gets Hub Core's Vue pages on those two rows (`service/contractors/money_viewer.py`) | At once |

## A company app's rows

```python
# acme_custom/hooks.py
hub_erp_role_choices = ["acme_custom.access.role_choices.role_choices"]

# acme_custom/access/role_choices.py
from hub_erp.access.choices import FIELD_SERVICE
from hub_erp.access.types.role_choice import RoleChoice


def role_choices():
	return [RoleChoice(FIELD_SERVICE, ("Acme Field Service",))]
```

- Hub Core's rows come first, then each company app's, in install order. A row for a key that already has one replaces
  the whole row, so the last installed app's wins. A row does not add to Hub Core's roles: list them all.
- A row whose key Hub Core does not know, a row with no role, and a `warranty_approver` row with two roles stop with a
  `SetupError` that names the key, so a typo does not do nothing in silence.
- The rows are read once a request.
- Hub Core makes none of these roles. A row that names a role the site lacks is skipped where a record is made (the
  Workspace, a Workflow, the Notification), and matches nobody where a person is checked. A record none of whose roles
  the site has is not made: a later run makes it, once a role is there.

## Read at once, or made once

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

## Not in the table

| What | Where a company changes it |
| --- | --- |
| Hub Core's own roles: Hub Agent, Hub User Manager, Hub AI Reader | Not a choice: they are Hub Core's service users ([Agent access](agent-access.md), [AI reader user](ai-reader-user.md)). A company may add rights to them on other DocTypes in its own app |
| Each AI agent's role, `Hub AI <agent>` | Made when missing for each agent of `agents.yaml` that signs in to ERPNext. Its rights are an admin's, live, in Role Permissions Manager; the company app may name its first rights once (`hub_erp_agent_rights`). Setup never resets them ([AI agent users](ai-agent-users.md)) |
| Supplier (a contractor user) and Customer (the guest shopper) | Not a choice: ERPNext's and Webshop's roles for these users |
| System Manager and All in module access | Frappe's own rules. The company's map is `hub_erp_module_access` ([Module access](module-access.md)) |
| The sign-in roles and each external app's roles | The hooks `hub_erp_roles` and `hub_erp_external_apps` ([Company hooks](company-hooks.md)) |
| Price Floor Override Role, Item Explorer's money columns | Their settings records ([Price floor](price-floor.md), [Item Explorer](item-explorer.md)) |
| The role rows in the JSON of Hub Core's own DocTypes, Pages and Reports | Frappe's own tools, as for any ERPNext record. A DocType: Role Permissions Manager (a Custom DocPerm row). A Page or a Report: a Custom Role. A Page's Custom Role adds its roles to the Page's own; a Report's Custom Role takes the place of the Report's own roles, so list them all |
