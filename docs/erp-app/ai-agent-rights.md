# AI agent rights

What an AI agent's key may do in ERPNext, what to do when it leaks, and how an admin changes a right. Setup is in
[AI agent users](ai-agent-users.md).

## Who owns what

| Owner | What | Changed how |
| --- | --- | --- |
| `agents.yaml` (company repo) | Which agents exist, which of them sign in to ERPNext, and which MCP tool names each agent's connection offers | A file edit, then `just erpnext setup` and `just open-webui setup` |
| ERPNext (an admin, live) | What each agent's role may do: its rows in Role Permissions Manager, the agent user's User Permissions, and the user's Enabled box (the kill switch) | Role Permissions Manager, User Permission list, User form |
| Hub Core | Making each agent's user, role and key when missing, and the key lines in `secrets/<env>.env` | A Hub Core release |

## What the role controls

An agent user is a normal ERPNext user, and its own role, set by an admin, is the only control. Its key acts with
that user's rights, and it works on the whole REST API (`/api/resource`, `/api/method`), not only on the MCP
endpoint. Give the role read rights only: a Write, Create, Submit or Delete row lets the agent's key change those
records. But a role with read rights only does **not** make the key read-only (below). Frappe's own rules decide
the rest:

- The automatic roles every desk user gets (`All`, `Desk User`) give the agent user what they give everyone.
- A record shared with the agent user, or with everyone, may be read by it.
- A field above level 0 follows Frappe's own rule: when the agent's role may read a DocType, the agent also sees the
  fields of a higher level that `All` or `Desk User` may read there (for example Lead and Project at level 1).
- System Settings > Agent Instructions goes to every MCP client. Keep secrets and private rules out of it.
- MCP is on for every desk user, as Frappe ships it.

Each connection should list only the tools its prompt uses. `search_doctypes` lists every DocType name and
`get_doctype_schema` any DocType's fields, so a public agent gets neither.

### A read-only agent can still create records

On Frappe 16 the automatic roles `All` and `Desk User` may create records of 23 DocTypes, so the agent's key may
too, whatever its own role says. The main ones are Contact, Address, ToDo, Note, File, Event, Tag, Kanban Board
and Reminder. In a test, a key whose role had Read on Contact only made a Contact, a ToDo and a public Note. To
see the full list on a site, open the report "User Doctype Permissions" for the agent user. Hub Core does not
change the rights of `All` or `Desk User`: they are every desk user's rights.

### A password set with the key outlives a new key

Frappe shares each user's own User record with that user, with write. So whoever holds an agent's key can set the
agent user's password, and then sign in to the full Desk with it. `agent-key-rotate` gives a new key pair only:
the old key stops, but that password still signs in. Only the kill switch (Enabled off) stops both.

## A leaked key

In this order:

1. **Kill switch**: untick Enabled on the agent's User. Its key and any password it set stop at the next call.
2. **Reset the password**: on the same User form, set a new random password, and keep it nowhere. The agent
   needs no password.
3. **Rotate**: `just erpnext agent-key-rotate <env> <agent>`, then `just open-webui setup <env>`
   ([Setup](ai-agent-users.md#setup)).
4. Tick Enabled again when the agent should work again. Setup never turns it back on.

## Changing a right, and its history

All live, in ERPNext, as System Manager:

- **Role Permissions Manager**: pick the role `Hub AI <agent>`, give or take a right. The next tool call uses it.
- **User Permission**: limit which records of a DocType the agent user sees.
- **Permission Inspector**: pick the agent's user, a DocType, a record and a right; it says yes or no and why.
- **Report "User Doctype Permissions"**: everything one user may do, DocType by DocType.
- **Kill switch**: untick Enabled on the agent's User. Its key stops at the next call.

Frappe's **Permission Log** keeps who changed a Custom DocPerm row, a User Permission or a user's roles, when, and
the values before and after.

## Built-ins checked

| Built-in | Used? | Why |
| --- | --- | --- |
| Frappe's MCP endpoint (`frappe/mcp/`) | Yes | The way the agents call ERPNext. Its tool list is fixed in Frappe; its tools keep Frappe's permission checks |
| Role (one per agent) | Yes | Carries the agent's rights. Desk access, because the MCP endpoint needs the `Desk User` role |
| Custom DocPerm (Role Permissions Manager) | Yes, the main tool | Per role, DocType and level; live; logged |
| User Permission | Yes, for rows | Limits which records the agent user sees; live; logged |
| DocPerm in a DocType's JSON | No | The DocType's shipped standard; a change needs code and a migrate |
| Role Profile | No | Groups roles for people; an agent has one role |
| Module Profile, blocked modules | No | Desk menus only, not API data |
| DocShare | No | Per record, and a share gives the agent user that record past its role's rows |
| User Type (not System User) | No | Its users are not System Users, so the MCP endpoint refuses them |
| User "Restrict IP" | No | Open WebUI and the tunnel both reach ERPNext from the Docker network |
| OAuth scopes | No | They do not limit which API or MCP tool a token may use |
