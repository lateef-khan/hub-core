# AI agents: the ERP's list

The ERP's list of the company's Agno agents and workflows. A company app names each one in its `hooks.py`, under
`hub_erp_agents`. The ERP reads that list and makes one **AI Agent** record per agent, in the System sidebar next to
Traces. The agent's own ERP user, role and key are in [AI agent users](ai-agent-users.md).

## The hooks list

```python
# acme_custom/hooks.py
hub_erp_agents = [
	{
		"name": "mail-drafter",
		"title": "Mail drafter",
		"module": "acme_custom.agents.mail_drafter",
		"kind": "workflow",
		"schedule": "*/15 7-17 * * *",
		"rights": {
			"Customer": ["dealer_check"],
			"Delivery Note": ["tracking_lookup"],
		},
	},
]
```

| Field | Needed | What it is |
| --- | --- | --- |
| `name` | Yes | Lower-case letters, digits, `-` and `_`. The agent's one name: its user `hub-ai-<name>@erp.invalid`, its role `Hub AI <name>`, its key `ERPNEXT_AGENT_AUTH_<NAME>`, its AI Agent record, and its id in Agno |
| `title` | No | What the AI Agent list shows. Empty: the name |
| `module` | Yes | The package that defines the agent, inside the app's own `agents` package: `<app>.agents.<package>`. The app must have its folder |
| `kind` | Yes | `agent` or `workflow` |
| `schedule` | No | A cron line. Empty: the agent runs only when it is called by name or chatted with |
| `rights` | No | The first rights of the agent's role, given once: `{DocType: [right, ...]}` ([First rights](ai-agent-rights/first-rights.md)) |
| `chat` | No | `True`: the [Ask AI chat](ask-ai/agno.md) talks to this agent. One entry at most, and an agent, not a workflow |

The framework gathers the key from every installed app (`frappe.get_hooks`), and the ERP keeps the app of each entry
(`hub_erp/ai_agents/agent_list.py`). The shape is `AgentEntry` (`ai_agents/types/agent_entry.py`): Hub Core owns it, so
an unknown field stops setup. These stop setup and migrate too, with a message that names the app and the entry:

- a field of the wrong type, a `kind` that is not `agent` or `workflow`, a `name` with other letters;
- a `module` outside `<app>.agents`, or one whose folder the app does not have;
- a `schedule` that is not a cron line (`croniter`, as the framework's Scheduled Job Type checks it);
- one name in two entries, even in two apps;
- two names that give one key, such as `mail-drafter` and `mail_drafter`;
- `chat` on a workflow, or on two entries.

## The AI Agent record

One record per agent, named by its name. Only System Manager reads and changes it; nobody makes or deletes one by hand.

| Field | From | What it is |
| --- | --- | --- |
| Agent, Title, Kind, App, Module, Schedule | The hooks entry | Read-only |
| Service | The source | `Agno`: an entry of `hub_erp_agents`. `Open WebUI`: an agent of `agents.yaml` that signs in to the ERP, with no entry. An agent in both is `Agno` |
| Enabled | The agent's user | The user's own Enabled box. Saving the record with it off turns the user off, so the key stops at once. Turning the user off in the User form turns the record off too |
| Paused | The admin | Stops only the agent's schedule. Calls by name and the chat still work |
| Listed | Site setup | Off when neither `hub_erp_agents` nor `agents.yaml` lists the agent any more. The record stays, and setup turns its user off |
| User, Role | The name | Links. The role's rights are changed in Role Permissions Manager, live |
| Ask AI Roles | The admin | The roles whose people may use this agent in the [Ask AI chat](ask-ai/index.md). None: nobody may |

The code is `hub_erp/ai_agents/agent_records.py` and `hub_erp/hub_erp/doctype/ai_agent/`.

### When the records are written

- **Site setup**, step 9b ([Site setup](site-setup.md#site-setup)), after it makes the users: a record for each agent
  of both lists, and Listed off for the others.
- **Migrate** (`after_migrate`): a record for each entry of `hub_erp_agents`. Migrate does not know `agents.yaml`, so
  it marks no record as not listed.

An agent gets its record once its user is there. A new entry gets its user, and so its record, from the next
`just erpnext setup`. Setup and migrate write only what the lists say. Enabled follows the user; Paused and the Ask AI
roles are the admin's, and no list or code sets them.

### Ask AI roles

The Ask AI route (`hub_erp/ask_ai/api.py`) runs the site's Ask AI agent only for a person who has one of the Ask AI
roles on that agent's record. A person with none, an agent with no role, or an agent with no record: the chat shows
"None of your roles may use the Ask AI agent ...". These roles live only on the record. An admin sets them in the
ERP, and no hooks list or setup step changes them.

## Not here yet

Nothing in the ERP runs an agent on its schedule yet: Schedule and Paused are shown and kept. The ERP background jobs
that call Agno still pick Open WebUI or Agno in AI Job Settings ([An ERP job calls Agno](../agno/erp-jobs.md)). Agno
serves the entries of its `agents.json` ([agno-image/README.md](../../agno-image/README.md)); the build that writes that
file from this list is not here yet.
