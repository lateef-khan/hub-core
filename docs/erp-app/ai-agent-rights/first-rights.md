# First rights

What a new AI agent role may read on its first setup. The agent users themselves are in
[AI agent users](../ai-agent-users.md).

A new agent role has no permission row, so the agent reads nothing. The company app may name each agent's first
rights with a function under `hub_erp_agent_rights` in its `hooks.py` ([Company hooks](../company-hooks.md)):

```python
# hooks.py
hub_erp_agent_rights = ["acme_custom.agents.first_rights"]


# acme_custom/agents.py
def first_rights():
	return {"mail-drafter": {"Contact": ["read"], "Customer": ["read"]}}
```

Each right is a level 0 right, written **once** per role, DocType and right (the site default
`hub_erp_agent_rights_granted`). A right an admin later takes away stays away. A DocType the site lacks is skipped
and gets its right on a later run. A right name the framework does not have stops setup before any change. Hub Core itself
names no DocType. A User Permission (for example "this agent sees only these Customers") is the company's own
setup step (`hub_erp_setup_steps`) or an admin's.
