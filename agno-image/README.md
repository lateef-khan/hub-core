# agno-image: the Hub's AgentOS

Agno's AgentOS server (<https://docs.agno.com/>), a FastAPI app on port 7777, with the company's agents. It
keeps its data (sessions, runs, memory, traces) in `agno_*` tables in the Postgres database at
`AGNO_DATABASE_URL`. The company's agents come in as a read-only folder at run time, not in the image, so
the release workflow pushes one image for every company as `ghcr.io/lateef-khan/hub-agno:<version>`.
A company's stack runs it as the optional `agno` app (`template/hub/README.md`, "Agno"). What Agno is for
in the Hub is in [docs/agno/index.md](../docs/agno/index.md).

Why an image of our own: Agno ships no image, only a template that builds one from source. This one pins
Agno, turns its telemetry off, and refuses to start without a key.

## Settings

| Variable | What it is |
|---|---|
| `OS_SECURITY_KEY` | Required. Every call except `/`, `/health`, `/info`, `/docs` and `/openapi.json` must send `Authorization: Bearer <key>`. Agno has no auth without it, so the app stops at start and names it |
| `AGNO_DATABASE_URL` | Required. The URL of its Postgres database, as `postgres://<role>:<password>@<host>:5432/<database>`. The app sets the `psycopg` driver. Agno makes its tables at start |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional. An OTLP/HTTP collector's base address; the agents' traces go to `<it>/v1/traces`. Empty: no traces |
| `OTEL_BASIC_AUTH_USERNAME`, `OTEL_BASIC_AUTH_PASSWORD` | Optional. The collector's Basic sign-in (Grafana Cloud: the instance id and a token). The same names as Open WebUI and the hub program |
| `OTEL_SERVICE_NAME` | Optional. The service name on the traces |
| `MODEL_BASE_URL`, `MODEL_API_KEY`, `MODEL_ID` | Required when an agent file calls `company_model()`, which stops the import and names a missing one |
| `ERP_MCP_URL` | Optional. The ERP's MCP endpoint for `erp_tools()`. Empty: `http://erpnext:8080/api/v2/mcp`, the stack's ERP |
| `ERPNEXT_AGENT_AUTH_<AGENT>` | Required for each agent that uses `erp_tools`: its ERP key, `token <key>:<secret>` |
| Any other | The company's agents read the container's environment as they like |

Telemetry is off in two places, because Agno sends usage events unless both are off
(<https://docs.agno.com/telemetry.md>): `AgentOS(telemetry=False)` in `app/main.py`, and
`AGNO_TELEMETRY=false` in the `Dockerfile`.

## The company's agents

The company's `agno/agents/` folder is mounted read-only at `/srv/agno/agents`. Its `__init__.py` lists
`AGENTS`, and `TEAMS` and `WORKFLOWS` when it has any, of plain Agno objects; `app/company_agents.py`
imports it as the package `agents` and passes the lists to `AgentOS`. No folder: an AgentOS with no agent.
The image has Agno with its `os`, `mcp` and `openai` extras, so an agent can use any package of
`requirements.txt` and nothing else.

`hub_agno` (`hub_agno.py`) holds only Hub Core's wiring; everything else in an agent file is Agno's own:

- `company_model()`: an `OpenAILike` model from `MODEL_BASE_URL`, `MODEL_API_KEY` and `MODEL_ID`, any
  OpenAI-compatible server. An agent may use any other Agno model class the image has.
- `erp_tools([...])`: the ERP's MCP tools, cut to the named tools, at `ERP_MCP_URL`. It is the only code
  that names the ERP: its address and its key name, `ERPNEXT_AGENT_AUTH`.

An agent file never names an address or a key, so a key can only go to its own service. `erp_tools` is an
`AgentKeyTools`: MCP tools that send the `Authorization` header of the one agent that uses them, on the
handshake and on each run. The loader knows only that rule, not the ERP. For each such toolkit of an agent
of `AGENTS` or a member of `TEAMS` (and of their teams), it takes the key variable from the toolkit's key
name and the agent's id, as Open WebUI's `agents.yaml` does
([docs/rust/setup/agent-headers.md](../docs/rust/setup/agent-headers.md)): `<NAME>_<AGENT>`, the id in upper
case with `-` as `_` (`ERPNEXT_AGENT_AUTH_MAIL_DRAFTER`). It stops, naming what is wrong, when:

- such an agent has no id, or an id with anything but lower-case letters, digits, `-` and `_`;
- two such agents give one key variable (`mail-drafter` and `mail_drafter`);
- one toolkit is in the tools of two agents;
- a toolkit is on a team, or on an agent that only a workflow names: it has no agent to send the key of;
- at start, an agent's key is not set.

An import reads no key, so two commands need no database, no AgentOS key, no ERP and no network:

- `python -m app.agent_keys [NAME]` prints `<agent> <NAME>_<AGENT>` for each agent with a toolkit of key
  name `NAME`, or of any key name without `NAME`: the same lines as `hub-agents agent-keys [NAME]`. Only
  these lines go to stdout.
- `python -m app.check` imports every agent and builds the app.

## Build and test

```sh
docker build -f agno-image/Dockerfile -t ghcr.io/lateef-khan/hub-agno:local agno-image
agno-image/test/test.sh ghcr.io/lateef-khan/hub-agno:local
```

`test/test.sh` runs the image with a throwaway `pgvector/pgvector:pg16` on an internal Docker network, so
it needs no internet and no real key. With no agents folder, it checks that the start fails without
`OS_SECURITY_KEY` and names it, that `/health` is 200, that `GET /agents` is 401 without the key and an
empty list with it, that the `agno_*` tables are in the database, and that a span reaches a fake collector
at `/v1/traces` with the Basic sign-in. Then it mounts `test/agents/`, one agent with `company_model()` and
`erp_tools(["get_document"])`, with a fake model (`test/fake_model.py`) and a fake ERP
(`test/fake_erp_mcp.py`) at `ERP_MCP_URL`. It checks that `app.agent_keys` lists the agent and `app.check` passes, both on
no network; that a missing ERP key stops the start and names it; and that a run answers with the ERP
tool's answer, the model is offered only `get_document`, and every ERP call sends the agent's key. The
release workflow runs it before it pushes; CI on a pull request does not build the image.

CI runs Ruff on the folder with the settings in `pyproject.toml`, and the unit tests of the loader and
`hub_agno` (`test/test_*.py`) with `requirements.txt`:

```sh
cd agno-image && python -m pytest test
```

## Bump Agno

1. Read Agno's release notes (<https://github.com/agno-agi/agno/releases>) for the versions in between.
2. Change the `agno[os]` pin in `requirements.in`, then rebuild `requirements.txt` with the command at
   the top of `requirements.in`.
3. Build the image and run `test/test.sh`.
4. Company agent files call Agno directly. In the release notes, list each Agno change that breaks one
   (Agno's v3 removed `MultiMCPTools`, for example). Each company runs `just agno check` after it takes the
   release. A major version also needs Agno's database migration (<https://docs.agno.com/other/v3-migration>).
