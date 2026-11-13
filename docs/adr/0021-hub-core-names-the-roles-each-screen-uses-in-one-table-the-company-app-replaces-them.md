# Hub Core names the roles each screen uses in one table; the company app replaces them

Some Hub Core screens and actions need a role name: who sees the Service Desk, who accepts the AI agent's drafts, who opens Field Service, who is told that an address service went down. Which role does that is the company's choice. Hub Core used to type an ERPNext role name in each place, so a company that wanted another role had to edit the record by hand, and for a live check (the Field Service menu row) it could not change it at all.

Hub Core now keeps these choices in one table, `hub_erp/access/choices.py`, one row per screen or action. Each default is the role name the code used before, so a site with no company row works as before. A company app replaces a row with a function under the hook `hub_erp_role_choices`: Hub Core's rows first, then each app's in install order, and the last row for a key wins, as `hub_erp_search_rules` does. A row with an unknown key, with no role, or with two roles where the record takes one stops setup.

Each row still ends in Frappe's own record or call: Workspace roles, a Role's home page, Workflow transitions, Custom DocPerm, Notification recipients, `get_users_with_role`, the portal menu. A row that feeds a record Hub Core makes once (the Service Desk Workspace, the review Workflows, the draft-PO Notification) is read only when the record is made. After that the record is the site's to edit in Desk, and a later row change does not reach it; a company brings an existing site in line with a script of its own. A row read on each request (the Field Service row, the warranty approver default, the outage alert) follows at once.

Hub Core's own roles (Hub Agent, Hub User Manager, Hub AI Reader), the roles ERPNext gives its own users (Supplier for a contractor, Customer for a shopper), and the role rows in the JSON of Hub Core's own DocTypes, Pages and Reports are not in the table. A company changes the JSON rows with Frappe's own Role Permissions Manager and Custom Role, as for any ERPNext record.

We did not add a settings field per choice (nine fields in nine places, for values the company sets once in code), let a migrate rewrite the made-once records to match the table (it would undo a person's edit in Desk), or put Hub Core's Pages and Reports in the table (Custom Role already does it, and the company keeps that code in one place of its own).

This carries ADR 0011 into the ERP app: Hub Core owns how a role is used, and the company owns which role it is.
