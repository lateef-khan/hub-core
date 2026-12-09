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

- The `agno` app of the company stack: off until a company picks it. It runs the image with its own
  database on the shared Postgres server, reachable only by the stack's containers at `http://agno:7777`.
  How to turn it on and how to write an agent are in `template/hub/README.md`, "Agno".

- The kit, `hub_agno`: the company's model, and Hub Core's built-in tools in `hub_agno/tools/`, one service
  per file: the ERP (`erp_tools`) and Hub Core's Microsoft 365 mail server for Outlook
  (`outlook_mail_tools`, and `Mailbox` for a workflow step). A company's own tools live in its own
  `agno/agents/tools/`, and an agent uses both. An agent writes `from hub_agno import ...`, whatever file a
  name is in.

- The company's own agents, in its `agno/agents/` folder: one Python file per agent, in plain Agno code,
  listed in `agno/agents/__init__.py`. This is Agno's own way: its docs and its own apps define agents in
  Python and list them in the one `AgentOS(agents=[...])` call. Agno's YAML config holds only the text a
  screen shows, so it cannot hold an agent. Agents built in Agno's Studio screen and saved in the database
  are not used: Studio on a server is a paid plan, its agents are outside git and untested, and the ERP
  setup could not find them.

- An agent that reads the ERP signs in as its own ERP user, with the same user, role and
  `ERPNEXT_AGENT_AUTH_<AGENT>` key as an agent of Open WebUI's `agents.yaml`. An agent may be in both apps
  at once while it moves from one to the other: it stays one ERP user with one key. See
  [AI agent users](../erp-app/ai-agent-users.md).

- The ERP's Ask AI chat talks to each agent an admin opened to the person's roles, through the ERP, with read
  tools only, and that agent reads only what the person who asks may read. See
  [Ask AI: the agent in Agno](../erp-app/ask-ai/agno.md).

- The ERP runs an agent of `hub_erp_agents` on Agno by its name, with a job note, and the Runs On switch of its AI
  Agent record picks Open WebUI or Agno while the company moves: [The ERP runs an agent by name](erp-jobs.md). Its
  schedule, Run Now, items and last run: [The ERP's agent schedule](erp-schedule.md). The client under it, and the
  Agno traps it handles: [The ERP's Agno client](erp-client.md).
