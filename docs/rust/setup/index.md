# setup settings

`hub-agents setup` runs once, on demand, and is safe to run again: it finds every item by name and
writes only what differs. An item that fails is logged and skipped; the exit status is then 1.
Standard output holds only `OPENWEBUI_<ACCOUNT>_TOKEN=<key>` and `OPENWEBUI_<ACCOUNT>_PASSWORD=<password>`
lines, two for each service account (`OPENWEBUI_HUB_TOKEN`, `OPENWEBUI_HUB_PASSWORD`); everything else is
on standard error. A run sets an account's password only when the environment holds none for it
(`OPENWEBUI_<ACCOUNT>_PASSWORD`); with one, it signs in with it and leaves the password alone, because a
new password would end the sign-in of the running program. A stored password the account does not take
is an error that says to empty it and run again. The service accounts go in a
`Service accounts` group, the only group setup lets make API keys. An account at `@service.local`
that `agents.yaml` no longer lists is removed, so the two accounts the `hub` account replaced go at
the next run; no other address is touched.

| Setting | Meaning |
|---|---|
| `OPENWEBUI_SETUP_URL` | Open WebUI's address (required) |
| `OPENWEBUI_SETUP_TOKEN` | An administrator's API key (required) |
| `OPENWEBUI_SETUP_AGENTS` | Path of the company's `agents.yaml` (required); prompt files are named relative to its folder |
| `OPENWEBUI_SETUP_HUB_DIR` | Hub Core's Open WebUI folder (required); `tools/*.py` are Python tools, `filters/*.py` are filters that apply to every model, and `skills/` holds skills and docs (see [Skills and pinned parts](skills.md)) |
| `OPENWEBUI_SETUP_COMPANY_TOOLS` | The company's own Python tools, `*.py`; blank means none |
| `OPENWEBUI_SETUP_COMPANY_FILTERS` | The company's own Python filters, `*.py`; blank means none. A filter runs only for the agents that name it under `filters:` |
| `OPENWEBUI_SETUP_LOGO` | The brand logo, a PNG, JPEG, GIF or WebP file; it becomes the picture of every agent model and is updated when the file changes. An SVG, or any other type, stops the program (Open WebUI refuses SVG pictures and turns an invalid one into no picture). Blank leaves Open WebUI's default picture |
| `OPENWEBUI_SETUP_TERMINAL_KEY` | The key Open WebUI signs in to the Hub terminal with (compose passes `OPENWEBUI_TERMINAL_API_KEY`, and only while `OPENWEBUI_TERMINAL_ENABLED` is `true`). Blank while an agent has `terminal: true` is a failed item that names `OPENWEBUI_TERMINAL_API_KEY` and says the terminal must be on; with no such agent it is not read |
| `OPENWEBUI_SETUP_TERMINAL_URL` | The Hub terminal's address as Open WebUI reaches it; blank means `http://open-terminal:8000`, the compose service |

[Agent headers and `agent-keys`](agent-headers.md): the `headers` and `agent_headers` of a server, and the `agent-keys` command.

```yaml
base_model: <provider model id>     # hidden record, granted to every group; the agents' model unless one names its own
task_model: <model id>              # optional: runs Open WebUI's titles, tags and follow-ups
servers:
  <id>: { url: <mcp url>, headers: { <Header>: <ENV_NAME> }, agent_headers: { <Header>: <ENV_NAME> } }
service_accounts: [hub]
agents:
  <agent>:
    model: <id>
    name: <shown name>
    base_model: <provider model id> # optional: this agent's own model; default is the top-level base_model
    effort: low                     # optional: low, medium or high; default is Open WebUI's own
    fallback_models: [<provider model id>]   # optional: hidden copies of this agent on these models, in order (see below)
    prompt: <file>
    groups: [<role>]                # one Open WebUI group per role, named like it
    tools: { <server>: [<tool>] }   # one connection <server>-<agent>, filtered to these tools
    python_tools: [<id>]
    filters: [<id>]                 # company Python filters that run for this agent only (see below)
    skills: [<name>]                # loaded on demand: a skill or doc whose id is <name>
    pinned: [<name>]                # always in the prompt: a skill or doc whose id is <name>
    compact_token_threshold: 60000  # optional: summarize a chat longer than this many tokens
    terminal: true                  # optional: the Hub terminal (see below); default false
```

The agents the Hub's program asks (guest, phone) list `Service accounts` in `groups`. Open WebUI
answers "Model not found" to a user who has no read grant on the model and on every model it is built
on, and that group is the one the `hub` account is in. Setup also grants the group the base model and
the Python tools those agents name.

Each part below has its own page:

- [Company filters](company-filters.md): a company's own Open WebUI filters and `filters:`.
- [A model and a reasoning effort for one agent](model-and-effort.md): `base_model:` and `effort:`.
- [Fallback models for one agent](fallback-models.md): `fallback_models:` and the hidden copies.
- [Open WebUI's built-in tools](builtin-tools.md): `builtin_tools:`.
- [Skills and pinned parts](skills.md): `skills:`, `pinned:` and how setup names and writes them.
- [The Hub terminal](terminal.md): `terminal: true`.
- [What setup sets in Open WebUI for every company](what-setup-sets.md): the settings setup writes.
