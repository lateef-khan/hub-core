# First rights

What a new AI agent role may read on its first setup. The agent users themselves are in
[AI agent users](../ai-agent-users.md).

A new agent role has no permission row, so the agent reads nothing. The company app names each agent's first rights
in its `hooks.py` ([Company hooks](../company-hooks.md)), in one of two places.

An Agno agent: the `rights` of its entry of `hub_erp_agents` ([AI agents](../ai-agents.md)). A right is a standard
right (`read`) or a custom right, a Permission Type of the DocType on the site, such as `tracking_lookup` on Delivery
Note:

```python
hub_erp_agents = [
	{
		"name": "mail-drafter",
		"module": "acme_custom.agents.mail_drafter",
		"kind": "workflow",
		"rights": {"Customer": ["read"], "Delivery Note": ["tracking_lookup"]},
	},
]
```

An agent of `agents.yaml`: a function under `hub_erp_agent_rights`, with standard rights only:

```python
# hooks.py
hub_erp_agent_rights = ["acme_custom.agents.first_rights"]


# acme_custom/agents.py
def first_rights():
	return {"mail-drafter": {"Contact": ["read"], "Customer": ["read"]}}
```

Each right is a level 0 right, written **once** per role, DocType and right (the site default
`hub_erp_agent_rights_granted`). A right an admin later takes away stays away. A DocType the site lacks is skipped
and gets its right on a later run. A right name that is neither a standard right nor a Permission Type of its DocType
stops setup before any change. Hub Core itself
names no DocType. A User Permission (for example "this agent sees only these Customers") is the company's own
setup step (`hub_erp_setup_steps`) or an admin's.
