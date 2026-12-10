# Ask AI: who may ask which agent

Each AI Agent record has **Ask AI Roles** ([AI agents](../ai-agents.md#the-ai-agent-record)).

The [Ask AI chat](index.md) offers a person each Agno agent (Kind Agent, Listed, Enabled, Runs On `Agno`)
with one of the person's roles among its Ask AI roles; never a workflow. With none, the person sees no Ask AI button;
with two or more, a picker. The Ask AI routes (`hub_erp/ask_ai/api.py`) check this on each call: an agent the person
may not use gets "None of your roles may use the Ask AI agent ...". A website user is checked the same way, so an admin
who adds a website role to a record lets those users ask that agent. These roles live only on the record. An admin
sets them in the ERP; no hooks list or setup step changes them.
