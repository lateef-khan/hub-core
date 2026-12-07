# AI agent users

Each AI agent that reads the ERP signs in as **its own ERP user**, with its own role and its own key. An admin
sets what the role may read **live in the ERP**: no file edit and no redeploy. The agent user's own roles are the
only control: the framework's automatic roles (`All`, `Desk User`) and records shared with it give it nothing
([Only the agent's own roles count](ai-agent-rights/own-roles.md)). What the key may do, who owns what, and what to
do when a key leaks are in [AI agent rights](ai-agent-rights/index.md).

The agents reach the ERP through the framework's own MCP endpoint, `POST /api/v2/mcp` (from Open WebUI and
Agno: `http://erpnext:8080/api/v2/mcp`; Agno's `AGNO_ERP_MCP_URL` may move it). The framework version 16 has it built in; System Settings > Enable MCP turns it on and off.

## What each agent gets

An agent of the company's `open-webui/agents.yaml` gets an ERP identity when it uses a server whose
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

An agent of the company's `agno/agents/` gets the same identity when its tools hold `erp_tools([...])` (Hub
Core's `agno-image/README.md`).

| Thing | Name | For the agent `mail-drafter` |
| --- | --- | --- |
| User | `hub-ai-<agent>@erp.invalid` | `hub-ai-mail-drafter@erp.invalid` |
| Role | `Hub AI <agent>`, with desk access (the MCP endpoint refuses a user without it) | `Hub AI mail-drafter` |
| Key | `ERPNEXT_AGENT_AUTH_<AGENT>="token <key>:<secret>"` in `secrets/<env>.env`: the id in upper case, `-` as `_` | `ERPNEXT_AGENT_AUTH_MAIL_DRAFTER` |

The key name comes from the agent's id, so a typo cannot give one agent another agent's key. `agents.yaml` and
`agno/agents/` each refuse two agent ids that give the same key name (`mail-drafter` and `mail_drafter`), and an
id with anything but lower-case letters, digits, `-` and `_`.

An agent in both apps with one id, while it moves to Agno, is one agent: one user and one key, which both apps
send. Two ids that give one key name, one in each app, stop the setup.

These are not the people's roles (the Open WebUI groups in `groups:`).

## The old shared users

Hub Core up to v0.36.0 made two shared users, `hub-agent@erp.invalid` (role `Hub Agent`) and `hub-ai@erp.invalid`
(role `Hub AI Reader`). They are not agent users. Site setup (`ai_agents/shared_users.py`) turns each off, so its
key stops working; its key, roles and records stay, and no later run turns it on. Nothing reads
`ERPNEXT_AI_READER_AUTH` in `secrets/<env>.env` now.

## Setup

1. `just erpnext setup` (`hub/erpnext/site.sh`) asks each app which agents need an identity, and joins the two
   lists, each agent once:
   `just open-webui agent-keys <env> ERPNEXT_AGENT_AUTH` (reads `agents.yaml` only) and `just agno agent-keys <env>
   ERPNEXT_AGENT_AUTH` (imports `agno/agents/` on no network) each print `<agent> ERPNEXT_AGENT_AUTH_<AGENT>`.
   Neither needs its app running. In production each logs in to ghcr.io with Hub Core's key
   (`hub/registry/with-registry.sh --hub-core-only`). A failed read stops the setup. A company with neither `open-webui/agents.yaml` nor
   `agno/agents/__init__.py` has no agents.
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
   - An agent in neither list: its user is turned off, so its key stops at once. Then `site.sh` takes that
     agent's `ERPNEXT_AGENT_AUTH_<AGENT>` line out of `secrets/<env>.env`. It takes out no other line. The user and
     its role stay in the ERP.
   - It adds no permission row the company app does not name, removes none, and writes no User Permission.
4. `just open-webui setup` asks `just open-webui agent-keys <env>` for every agent's own key name, passes exactly
   those keys from `secrets/<env>.env` into the setup container, and gives the connection `erp-<agent>` the header
   `Authorization` with the value of `ERPNEXT_AGENT_AUTH_<AGENT>`. A missing value is a failed item that names the key, and only that agent's saved
   connection is kept as it is; the other agents go on.
5. `just agno up` (or `prod-up`, `prod-update`) asks `just agno agent-keys <env>` the same way, and passes exactly
   those keys from `secrets/<env>.env` into the AgentOS, where each agent's `erp_tools` sends its own. A missing
   key stops the start and names it.

Run `just erpnext setup` before `just open-webui setup` and `just agno up`. Setup owns the `ERPNEXT_AGENT_AUTH_<AGENT>` lines: do not
edit them by hand.

To give one agent a new key, run `just erpnext agent-key-rotate <env> <agent>`. It runs the same site setup with
`AI_AGENT_ROTATE=<agent>`: the agent's user gets a new pair, `site.sh` writes its line, and the old pair stops
working at once. No log line shows a key. Then restart each app the agent is in, so it sends the new key: `just
open-webui setup <env>`, and `just agno up` (or `prod-up`). An agent in neither list (or one that does not sign
in to the ERP) stops setup before any change.
A rotation changes only the key pair, not the agent user's password; for a leaked key, see
[A leaked key](ai-agent-rights/index.md#a-leaked-key).

A user turned off when its agent left both lists stays off when the agent comes back. Turn it on in the User form.

## First rights

A new agent role reads nothing until it has rights. The company app may name each agent's first rights: see
[First rights](ai-agent-rights/first-rights.md).
