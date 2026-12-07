# Agno

Agno (<https://docs.agno.com/>) is a Python framework for agents. Its AgentOS is a server that runs a
set of agents behind one REST API, and keeps their sessions, memory and traces in Postgres. Hub Core adds
it next to Open WebUI, one step at a time.

What Hub Core has today:

- The image, `agno-image/`: AgentOS with no agent, telemetry off, a required key, its data in a Postgres
  database. The release pushes it as `ghcr.io/lateef-khan/hub-agno:<version>`. Its settings, its test and
  how to bump Agno are in [agno-image/README.md](../../agno-image/README.md).

No company stack runs the image yet, and it has no agent. A company's own agents come in a later step.
