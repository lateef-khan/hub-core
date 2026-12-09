# Not in the table


| What | Where a company changes it |
| --- | --- |
| Hub Core's own role: Hub User Manager | Not a choice: it is the Hub's API user ([Run the front door](../run-the-front-door.md)). A company may add rights to it on other DocTypes in its app |
| Each AI agent's role, `Hub AI <agent>` | Made when missing for each AI agent that signs in to the ERP. Its rights are an admin's, live, in Role Permissions Manager; the company app may name its first rights once (`hub_erp_agent_rights`). Setup never resets them ([AI agent users](../ai-agent-users.md)) |
| Supplier (a contractor user) and Customer (the guest shopper) | Not a choice: the ERP's and Webshop's roles for these users |
| System Manager and All in module access | the framework's rules. The company's map is `hub_erp_module_access` ([Module access](../module-access.md)) |
| The sign-in roles and each external app's roles | The hooks `hub_erp_roles` and `hub_erp_external_apps` ([Company hooks](../company-hooks.md)) |
| Price Floor Override Role, Item Explorer's money columns | Their settings records ([Price floor](../price-floor.md), [Item Explorer](../item-explorer.md)) |
| The role rows in the JSON of Hub Core's DocTypes, Pages and Reports | the framework's tools, as for any ERP record. A DocType: Role Permissions Manager (a Custom DocPerm row). A Page or a Report: a Custom Role. A Page's Custom Role adds its roles to the Page's own; a Report's Custom Role takes the place of the Report's own roles, so list them all |
