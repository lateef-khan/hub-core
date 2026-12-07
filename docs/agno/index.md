# Agno

Agno (<https://docs.agno.com/>) is a Python framework for agents. Its AgentOS is a server that runs a
set of agents behind one REST API, and keeps their sessions, memory and traces in Postgres. Hub Core adds
it next to Open WebUI, one step at a time.

What Hub Core has today:

- The image, `agno-image/`: AgentOS with no agent, telemetry off, a required key, its data in a Postgres
  database. The release pushes it as `ghcr.io/lateef-khan/hub-agno:<version>`. Its settings, its test and
  how to bump Agno are in [agno-image/README.md](../../agno-image/README.md).

- The `agno` app of the company stack: off until a company picks it. It runs the image with its own
  database on the shared Postgres server, reachable only by the stack's containers at `http://agno:7777`.
  How to turn it on is in `template/hub/README.md`, "Agno".

It has no agent yet. A company's own agents come in a later step.
