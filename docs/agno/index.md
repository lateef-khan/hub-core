# Agno

Agno (<https://docs.agno.com/>) is a Python framework for agents. Its AgentOS is a server that runs a
set of agents behind one REST API, and keeps their sessions, memory and traces in Postgres. Hub Core adds
it next to Open WebUI, one step at a time.

What Hub Core has today:

- The image, `agno-image/`: AgentOS with telemetry off, signed in only by a run note the ERP signed, its
  data in a Postgres database.
  It serves the company's agents, and none when the company has none. The release pushes it as
  `ghcr.io/lateef-khan/hub-agno:<version>`. Its settings, `hub_agno`, the rules it checks at start, its
  test and how to bump Agno are in [agno-image/README.md](../../agno-image/README.md).

- Agno as a service of the ERP app: the `agno` service of the ERP's compose project (`hub/erpnext/agno/` of the
  company stack), off until a company picks `agno`. It runs with its own database on the shared Postgres server,
  reachable only by the stack's containers at `http://agno:7777`. `just erpnext up`, `prod-up` and `prod-update`
  start it after the ERP is up, with each agent's ERP key. How to turn it on, how to move from the old `agno` app
  and how to write an agent are in `template/hub/README.md`, "Agno".

- The company's Agno image, built with the ERP's. After the ERP image, `hub/erpnext/build.sh` builds the company's
  own `erpnext/agno/Dockerfile`, which copier writes once and then leaves to the company. Its few lines call
  `hub-agno-agents`, the script in `hub-agno` that holds the real steps
  ([agno-image/README.md](../../agno-image/README.md), "The build script"). In the new ERP image, with no network,
  it runs `python -m hub_erp.ai_agents.export` (`erp-app/hub_erp/hub_erp/ai_agents/export.py`). That reads
  `hub_erp_agents` from each app of `site_apps`, checks the entries as setup does, and writes `agents.json`, each
  such app's `agents` package (without `__tests__`) and the `agents` optional group of its `pyproject.toml`. Then
  it puts them on `hub-agno` at the pin, installs that group with the image's lock as constraints, and runs
  `python -m app.import_check` and `python -m app.check` with no network. The image is
  `<image_registry>/<stack>-erpnext-agno:<release>`; `just images-release` pushes it next to the ERP image, so one
  release deploys both and the ERP's list and Agno's code always match.

- The kit, `hub_agno`: the company's model (the model servers of the ERP's [AI settings](../erp-app/ai-settings.md),
  read every minute), and Hub Core's built-in tools in `hub_agno/tools/`, one service
  per file: the ERP (`erp_tools`) and Hub Core's Microsoft 365 mail server for Outlook
  (`outlook_mail_tools`, and `Mailbox` for a workflow step). A company's own tools live in its ERP app's `agents`
  package, and an agent uses both. An agent writes `from hub_agno import ...`, whatever file a name is in.

- The company's own agents, in its ERP app: one package of the app's `agents` package per entry of
  `hub_erp_agents` ([AI agents](../erp-app/ai-agents.md)), in plain Agno code. They import no ERP code: they run in
  Agno and reach the ERP through their tools. This is Agno's own way: its docs and its own apps define agents in
  Python and import them at start. Agno's YAML config holds only the text a screen shows, so it cannot hold an agent.
  Agents built in Agno's Studio screen and saved in the database are not used: Studio on a server is a paid plan,
  its agents are outside git and untested, and the ERP setup could not find them.

- The developer commands, `just agents` (`hub/agents/` of a company stack with `agno`): `new` writes an agent or a
  workflow and its test into the ERP app and prints its `hub_erp_agents` entry; `test` runs the agents' tests in the
  Agno image, on `hub_agno`'s `fake_model`, with no network; `check` runs the build's export, import check and
  `app.check` on the source as it is now; `dev` serves the source in place of the `agno` service and serves a saved
  change again. They are in `template/hub/README.md`, "The agents recipes".

- An agent that reads the ERP signs in as its own ERP user, with the same user, role and
  `ERPNEXT_AGENT_AUTH_<AGENT>` key as an agent of Open WebUI's `agents.yaml`. An agent may be in both apps
  at once while it moves from one to the other: it stays one ERP user with one key. See
  [AI agent users](../erp-app/ai-agent-users.md).

- The ERP's Ask AI chat talks to each agent an admin opened to the person's roles, through the ERP, with read
  tools only, and that agent reads only what the person who asks may read. See
  [Ask AI: the agent in Agno](../erp-app/ask-ai/agno.md).

- The intent router, `hub_agno.intent`: a classifier picks the intent of a caller's sentence, and the company's ERP
  method and a template answer it. What a company writes, how the AgentOS serves it, and the HTTP contract of its
  early `/intent` route and its run: [The intent router](intent-router.md).

- The ERP runs an agent of `hub_erp_agents` on Agno by its name, with a job note, and the Runs On switch of its AI
  Agent record picks Open WebUI or Agno while the company moves: [The ERP runs an agent by name](erp-jobs.md). Its
  schedule, Run Now, items and last run: [The ERP's agent schedule](erp-schedule.md). The client under it, and the
  Agno traps it handles: [The ERP's Agno client](erp-client.md).

- A company's intent router reads two small classifier models of its own. `just agents intent-train`,
  `intent-eval` and `intent-model-image` train them, pick each intent's thresholds and pack them in a private
  model image: [A company's intent models](intent-models.md).
