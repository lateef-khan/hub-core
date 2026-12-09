# Agent headers and `agent-keys`

A header of a server in `agents.yaml` names the environment variable that holds its value; a missing
one stops the program.

An `agent_headers` header gives each agent its own value instead: the connection `<server>-<agent>`
sends the variable `<NAME>_<AGENT>`, the agent id in upper case with `-` as `_`
(`ERPNEXT_AGENT_AUTH` gives `ERPNEXT_AGENT_AUTH_MAIL_DRAFTER` to the agent `mail-drafter`). The name
comes from the id, so one agent cannot be given another agent's value by a typo. A missing value is
a failed item that names the variable, and that agent's saved connection is kept as it is; the other
agents go on. The file is refused when two agents that send their own value give the same variable
(`mail-drafter` and `mail_drafter`), or when such an agent's id holds anything but lower-case
letters, digits, `-` and `_`. The ERP uses it so each agent reads as its own ERP user (see
`docs/erp-app/ai-agent-users.md`).

`hub-agents agent-keys [<NAME>]` reads `agents.yaml` only (`OPENWEBUI_SETUP_AGENTS`; no other setting)
and prints `<agent> <NAME>_<AGENT>` for each agent that uses a server whose `agent_headers` names
`<NAME>`, or every `agent_headers` name when there is no `<NAME>`. It changes nothing. `just
open-webui agent-keys <env> [<NAME>]` runs it (in production logged in to ghcr.io with Hub Core's key,
so the private image is pulled when it is not on the server yet). `just erpnext setup` calls that with
`ERPNEXT_AGENT_AUTH`, and joins its lines with those of `just agno agent-keys` (the agents of
`agno/agents/` that use `erp_tools`, Hub Core's `agno-image/README.md`), each agent once: an agent in both
apps is one ERP user with one key. `just open-webui setup` calls it without a name and passes exactly the
variables it prints from `secrets/<env>.env` into the setup container; no other agent key goes in.
