# AI agent users

Each AI agent that reads ERPNext signs in as **its own ERPNext user**, with its own role and its own key. An admin
sets what the role may read **live in ERPNext**: no file edit and no redeploy. A guard in hub_erp keeps every agent
user to reading, and to what its own role grants.

The agents reach ERPNext through Frappe's own MCP endpoint, `POST /api/v2/mcp` (from Open WebUI:
`http://erpnext:8080/api/v2/mcp`). Frappe 16 has it built in; System Settings > Enable MCP turns it on and off.

## What each agent gets

An agent of the company's `open-webui/agents.yaml` gets an ERPNext identity when it uses a server whose
`agent_headers` names `ERPNEXT_AGENT_AUTH`:

```yaml
servers:
  erp:
    url: http://erpnext:8080/api/v2/mcp
    agent_headers: { Authorization: ERPNEXT_AGENT_AUTH }
agents:
  mail-drafter:
    tools:
      erp: [list_documents, get_document]
```

| Thing | Name | For the agent `mail-drafter` |
| --- | --- | --- |
| User | `hub-ai-<agent>@erp.invalid` | `hub-ai-mail-drafter@erp.invalid` |
| Role | `Hub AI <agent>`, with desk access (the MCP endpoint refuses a user without it) | `Hub AI mail-drafter` |
| Key | `ERPNEXT_AGENT_AUTH_<AGENT>="token <key>:<secret>"` in `secrets/<env>.env`: the id in upper case, `-` as `_` | `ERPNEXT_AGENT_AUTH_MAIL_DRAFTER` |

The key name comes from the agent's id, so a typo cannot give one agent another agent's key. `agents.yaml` refuses
two agent ids that give the same key name (`mail-drafter` and `mail_drafter`), and an id with anything but
lower-case letters, digits, `-` and `_`.

These are not the people's roles (the Open WebUI groups in `groups:`). The shared AI reader user
(`hub-ai@erp.invalid`, [AI reader user](ai-reader-user.md)) is not an agent user, and the guard does not touch it.

## Who owns what

| Owner | What | Changed how |
| --- | --- | --- |
| `agents.yaml` (company repo) | Which agents exist, which of them sign in to ERPNext, and which MCP tool names each agent's connection offers | A file edit, then `just erpnext setup` and `just open-webui setup` |
| ERPNext (an admin, live) | What each agent's role may read: its rows in Role Permissions Manager, the agent user's User Permissions, and the user's Enabled box (the kill switch) | Role Permissions Manager, User Permission list, User form |
| Hub Core | The guard: what no agent user can ever do | A Hub Core release |

## Setup

1. `just erpnext setup` (`hub/erpnext/site.sh`) asks the hub program which agents need an identity:
   `just open-webui agent-keys <env> ERPNEXT_AGENT_AUTH` reads `agents.yaml` only and prints
   `<agent> ERPNEXT_AGENT_AUTH_<AGENT>` for each. It needs no Open WebUI. In production it logs in to ghcr.io with
   Hub Core's key (`hub/registry/with-registry.sh --hub-core-only`), so it works before `just open-webui prod-up`
   has pulled the image. A failed read stops the setup. A company
   with no `open-webui/agents.yaml` has no agents.
2. `site.sh` passes the list (`AI_AGENTS`) and each agent's current key line into the container as environment
   variables, never on a command line.
3. Site setup's "AI agents" step ([Site setup](site-setup.md#site-setup), step 9b, `ai_agents/agent_users.py`), for
   each agent:
   - Role missing: made, with desk access. Role there: **left as it is**.
   - User missing: made with that one role, on, no welcome mail. User there: **its roles and its Enabled box are
     left as they are**. An admin's Disable is the kill switch, and setup never turns the user back on.
   - Key: when the pair in `secrets/<env>.env` is not the user's (or there is none), a new pair. Site setup prints
     `AI_AGENT_PAIR <agent> <key> <secret>` on stdout, and `site.sh` writes `ERPNEXT_AGENT_AUTH_<AGENT>`. Any old
     pair stops working. No log line shows a key.
   - The first rights the company app names, once (below).
   - An agent no longer in the file: its user is turned off, so its key stops at once. Then `site.sh` takes that
     agent's `ERPNEXT_AGENT_AUTH_<AGENT>` line out of `secrets/<env>.env`. It takes out no other line. The user and
     its role stay in ERPNext.
   - It adds no permission row the company app does not name, removes none, and writes no User Permission.
4. `just open-webui setup` asks `just open-webui agent-keys <env>` for every agent's own key name, passes exactly
   those keys from `secrets/<env>.env` into the setup container, and gives the connection `erp-<agent>` the header
   `Authorization` with the value of `ERPNEXT_AGENT_AUTH_<AGENT>`. A missing value is a failed item that names the key, and only that agent's saved
   connection is kept as it is; the other agents go on.

Run `just erpnext setup` before `just open-webui setup`. Setup owns the `ERPNEXT_AGENT_AUTH_<AGENT>` lines: do not
edit them by hand.

To give one agent a new key, run `just erpnext agent-key-rotate <env> <agent>`. It runs the same site setup with
`AI_AGENT_ROTATE=<agent>`: the agent's user gets a new pair, `site.sh` writes its line, and the old pair stops
working at once. No log line shows a key. Then run `just open-webui setup <env>`, so the agent's connection sends
the new key. An agent that is not in `agents.yaml` (or does not sign in to ERPNext) stops setup before any change.

A user turned off when its agent left the file stays off when the agent comes back. Turn it on in the User form.

## First rights

A new agent role has no permission row, so the agent reads nothing. The company app may name each agent's first
rights with a function under `hub_erp_agent_rights` in its `hooks.py` ([Company hooks](company-hooks.md)):

```python
# hooks.py
hub_erp_agent_rights = ["acme_custom.agents.first_rights"]


# acme_custom/agents.py
def first_rights():
	return {"mail-drafter": {"Contact": ["read"], "Customer": ["read"]}}
```

Each right is a level 0 right, written **once** per role, DocType and right (the site default
`hub_erp_agent_rights_granted`). A right an admin later takes away stays away. A DocType the site lacks is skipped
and gets its right on a later run. A right name Frappe does not have stops setup before any change. Hub Core itself
names no DocType. A User Permission (for example "this agent sees only these Customers") is the company's own
setup step (`hub_erp_setup_steps`) or an admin's.

## The guard

The guard (`ai_agents/guard.py`) holds for a user named `hub-ai-<agent>@erp.invalid` only. Every other user keeps
Frappe's own rules.

| Rule | Frappe hook | What it does |
| --- | --- | --- |
| G1 | `auth_hooks` | The agent's key works only for `POST /api/v2/mcp`. A `tools/call` must name a tool Frappe itself marks read-only (`readOnlyHint`); `call_method`, `call_document_method`, `create_document`, `update_document`, `delete_document`, and any tool Frappe adds without that mark, are refused. Every other path (REST, `/api/method`, the desk) is refused. Hub Core keeps no list of tool names |
| G2 | `has_permission` and `permission_query_conditions`, both `"*"` | The agent's rights come **only** from its own role's rows at level 0. The automatic roles every user gets (`All`, `Guest`, `Desk User`) give it nothing, nor does a row with If Owner (an agent makes no record). A record it may not read is refused; a list of a DocType it may not read is empty. User Permissions still apply on top |
| G3 | DocShare `validate` | No record is shared with an agent user: a share skips the role's rows |
| G4 | User `validate` | An agent user holds exactly its own role. Adding System Manager or any other role to it is refused |

What the guard does not cover:

- A record shared with **everyone** is readable by an agent user. The Document Share Report (Everyone = 1) lists
  them.
- A field above level 0 follows Frappe's own rule: when the agent's role may read a DocType, the agent also sees the
  fields of a higher level that `All` or `Desk User` may read there (for example Lead and Project at level 1).
- System Settings > Agent Instructions goes to every MCP client. Keep secrets and private rules out of it.
- MCP is on for every desk user, as Frappe ships it.

Each connection should list only the tools its prompt uses. `search_doctypes` lists every DocType name and
`get_doctype_schema` any DocType's fields, so a public agent gets neither.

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
| Frappe's MCP endpoint (`frappe/mcp/`) | Yes | The one way in. Its tool list is fixed in Frappe; its read tools keep Frappe's permission checks |
| Role (one per agent) | Yes | Carries the agent's rights. Desk access, because the MCP endpoint needs the `Desk User` role |
| Custom DocPerm (Role Permissions Manager) | Yes, the main tool | Per role, DocType and level; live; logged |
| User Permission | Yes, for rows | Limits which records the agent user sees; live; logged |
| Frappe's tool annotations (`readOnlyHint`) | Yes, for G1 | Frappe says which tool only reads, so Hub Core keeps no list |
| `auth_hooks`, `has_permission`, `permission_query_conditions` | Yes, for G1 and G2 | Frappe's own places for a rule that can only take a right away |
| DocPerm in a DocType's JSON | No | The DocType's shipped standard; a change needs code and a migrate |
| Role Profile | No | Groups roles for people; an agent has one role |
| Module Profile, blocked modules | No | Desk menus only, not API data |
| DocShare | No, refused (G3) | Per record, and a share skips the role's rows |
| User Type (not System User) | No | Its users are not System Users, so the MCP endpoint refuses them |
| User "Restrict IP" | No | Open WebUI and the tunnel both reach ERPNext from the Docker network |
| OAuth scopes | No | They do not limit which API or MCP tool a token may use |
