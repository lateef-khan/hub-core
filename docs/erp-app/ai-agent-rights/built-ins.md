# Built-ins checked

Which of the framework's own tools for rights Hub Core uses for [AI agent rights](index.md), and why.

| Built-in | Used? | Why |
| --- | --- | --- |
| The framework's MCP endpoint (`frappe/mcp/`) | Yes | The way the agents call the ERP. Its tool list is fixed; its tools keep the framework's permission checks |
| Role (one per agent) | Yes | Carries the agent's rights. Desk access, because the MCP endpoint needs the `Desk User` role |
| Custom DocPerm (Role Permissions Manager) | Yes, the main tool | Per role, DocType and level; live; logged |
| User Permission | Yes, for rows | Limits which records the agent user sees; live; logged |
| DocPerm in a DocType's JSON | No | The DocType's shipped standard; a change needs code and a migrate |
| Role Profile | No | Groups roles for people; an agent has one role |
| Module Profile, blocked modules | No | Desk menus only, not API data |
| DocShare | No | Per record. Hub Core's guard makes a share give an agent user nothing |
| `has_permission` and `permission_query_conditions` hooks | Yes | Hub Core's guard: for an agent user, only its own roles count ([Only the agent's own roles count](own-roles.md)) |
| A scope on the API key | No | The framework has none ([frappe/frappe#44586](https://github.com/frappe/frappe/issues/44586)) |
| User Type (not System User) | No | Its users are not System Users, so the MCP endpoint refuses them |
| User "Restrict IP" | No | Open WebUI and the tunnel reach the ERP from the Docker network |
| OAuth scopes | No | They do not limit which API or MCP tool a token may use |
