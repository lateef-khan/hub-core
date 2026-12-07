# AI agent rights

What an AI agent's key may do in the ERP, what to do when it leaks, and how an admin changes a right. Setup is in
[AI agent users](../ai-agent-users.md).

- [First rights](first-rights.md): what a new agent role may read
- [Only the agent's own roles count](own-roles.md): Hub Core's guard that gives an agent user nothing through
  the framework's automatic roles or shares, what it does not cover, and which side records need a right of the agent's own

## Who owns what

| Owner | What | Changed how |
| --- | --- | --- |
| `agents.yaml`, `agno/agents/` (company repo) | Which agents exist, which sign in to the ERP, their MCP tools | A file edit, `just erpnext setup`, the app's `setup` or `up` |
| The ERP (an admin, live) | What each agent's role may do: its rows in Role Permissions Manager, the agent user's User Permissions, and the user's Enabled box (the kill switch) | Role Permissions Manager, User Permission list, User form |
| Hub Core | Making each agent's user, role and key when missing, and the key lines in `secrets/<env>.env` | A Hub Core release |

## What the role controls

An agent user's own role, set by an admin, is the only control. Its key acts with that user's rights, and it works
on the REST API (`/api/resource`, `/api/method`), not only on the MCP endpoint. Give the role read rights
only: a Write, Create, Submit or Delete row lets the agent's key change those records. The rest:

- The framework gives every desk user the automatic roles `All` and `Desk User`. For an agent user they give nothing,
  though on version 16 they may create Contacts, Addresses, ToDos, Notes, Files, Events and more.
- A record shared with the agent user, or with everyone, is not given to it. This includes the share of the
  agent user's User record, so the key cannot set the agent user's password.
- Both are Hub Core's guard, which says what it does not cover and which side records need a right of the
  agent's own: [Only the agent's own roles count](own-roles.md).
- A field above level 0 follows the framework's rule: when the agent's role may read a DocType, the agent sees the
  fields of a higher level that `All` or `Desk User` may read there (for example Lead and Project at level 1).
- System Settings > Agent Instructions goes to every MCP client. Keep secrets and private rules out of it.
- MCP is on for every desk user, as the framework ships it.

Each connection should list only the tools its prompt uses. `search_doctypes` lists every DocType name and
`get_doctype_schema` any DocType's fields, so a public agent gets neither.

## A leaked key

In this order:

1. **Kill switch**: untick Enabled on the agent's User. Its key and any password it set stop at the next call.
2. **Reset the password**, if the key could have leaked before Hub Core's guard ([Only the agent's own roles
   count](own-roles.md)) was on the site: a key then could set the agent user's password, which a new key does not
   change. On the User form, set a new random password, and keep it nowhere. The agent needs no password.
3. **Rotate**: `just erpnext agent-key-rotate <env> <agent>`, then `just open-webui setup <env>`
   ([Setup](../ai-agent-users.md#setup)).
4. Tick Enabled when the agent should work again. Setup never turns it back on.

## Changing a right, and its history

All live, as System Manager:

- **Role Permissions Manager**: pick the role `Hub AI <agent>`, give or take a right. The next tool call uses it.
- **User Permission**: limit which records of a DocType the agent user sees.
- **Permission Inspector**: pick the agent's user, a DocType, a record and a right; it says yes or no and why, and
  runs Hub Core's guard.
- **Report "User Doctype Permissions"**: what one user may do, by DocType. For an agent user it lists the
  rights of `All` and `Desk User`, which the guard takes away; check those with Permission Inspector.
- **Kill switch**: see [A leaked key](#a-leaked-key).

The framework's **Permission Log** keeps who changed a Custom DocPerm row, a User Permission or a user's roles, when, and
the values before and after.

## Built-ins checked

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
