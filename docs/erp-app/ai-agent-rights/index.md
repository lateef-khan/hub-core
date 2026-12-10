# AI agent rights

What an AI agent's key may do in the ERP, what to do when it leaks, and how an admin changes a right. Setup is in
[AI agent users](../ai-agent-users.md).

- [First rights](first-rights.md): what a new agent role may read
- [Only the agent's own roles count](own-roles.md): Hub Core's guard that gives an agent user nothing through
  the framework's automatic roles or shares, what it does not cover, and which side records need a right of the agent's own
- [Built-ins checked](built-ins.md): which of the framework's own rights tools Hub Core uses for agents, and why
- [The run note](run-note.md): the signed note that names the person an agent works for in an Ask AI run, and how it
  limits the agent's reads and lists to what that person may read

## Who owns what

| Owner | What | Changed how |
| --- | --- | --- |
| `agents.yaml`, `hub_erp_agents`, the ERP app's `agents` package (company repo) | Which agents exist, which sign in to the ERP, their MCP tools | A file edit, `just erpnext setup`, the app's `setup` or `up` |
| The ERP (an admin, live) | What each agent's role may do: its rows in Role Permissions Manager, the agent user's User Permissions, the user's Enabled box (the kill switch), and who may use the agent in Ask AI | Role Permissions Manager, User Permission list, User form, AI Agent record |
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
3. **Rotate**: `just erpnext agent-key-rotate <env> <agent>`, then restart the agent's apps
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
