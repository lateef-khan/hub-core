# agno-image: the Hub's AgentOS

Agno's AgentOS server (<https://docs.agno.com/>), a FastAPI app on port 7777, with the company's agents. It
keeps its data (sessions, runs, memory, traces) in `agno_*` tables in the Postgres database at
`AGNO_DATABASE_URL`. The release workflow pushes it as `ghcr.io/lateef-khan/hub-agno:<version>`, with no
company's agents. The agents come in at `/srv/agno/agents.json` and `/srv/agno/apps/` (below).
A company's ERP build makes its own image on this one, with its agents, and runs it as a service of the ERP app
(`template/hub/README.md`, "Agno"). What Agno is for
in the Hub is in [docs/agno/index.md](../docs/agno/index.md).

Why an image of our own: Agno ships no image, only a template that builds one from source. This one pins
Agno, turns its telemetry off, and signs in only what the ERP signed.

## Settings

| Variable | What it is |
|---|---|
| `JWT_VERIFICATION_KEY` | Required. The ERP site's Ed25519 public key, one OpenSSH line. Every call except `/`, `/health`, `/info`, `/docs` and `/openapi.json` must sign in with `Authorization: Bearer <run note>`, a JWT the ERP signed ([docs/erp-app/ai-agent-rights/run-note.md](../docs/erp-app/ai-agent-rights/run-note.md)); Agno's own JWT check verifies it. Agno has no auth without it, so the app stops at start and names it. `OS_SECURITY_KEY` is not used |
| `PROGRAM_JWT_VERIFICATION_KEY` | Optional. The Hub program's Ed25519 public key, one OpenSSH line. Agno also takes a run note the program signed, for the chat and the phone ([docs/rust/agno-switch.md](../docs/rust/agno-switch.md)) |
| `AGNO_DATABASE_URL` | Required. The URL of its Postgres database, as `postgres://<role>:<password>@<host>:5432/<database>`. The app sets the `psycopg` driver. Agno makes its tables at start |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional. An OTLP/HTTP collector's base address; the agents' traces go to `<it>/v1/traces`. Empty: no traces |
| `OTEL_BASIC_AUTH_USERNAME`, `OTEL_BASIC_AUTH_PASSWORD` | Optional. The collector's Basic sign-in (Grafana Cloud: the instance id and a token). The same names as Open WebUI and the hub program |
| `OTEL_SERVICE_NAME` | Optional. The service name on the traces |
| `ERP_SIGNING_KEY` | Agno's own key, 32 bytes in base64, which `just erpnext setup` writes. With it, Agno reads the model servers of the ERP's AI Settings at start and every minute, for `company_model()` ([docs/erp-app/ai-settings.md](../docs/erp-app/ai-settings.md)). Empty: no read, and a run of an agent that uses `company_model()` fails with "No model server" |
| `ERP_URL` | Optional. The ERP's base address for that read. Empty: `http://erpnext:8080`, the stack's ERP |
| `ERP_MCP_URL` | Optional. The ERP's MCP endpoint for `erp_tools()`. Empty: `http://erpnext:8080/api/v2/mcp`, the stack's ERP |
| `ERPNEXT_AGENT_AUTH_<AGENT>` | Required for each agent that uses `erp_tools`: its ERP key, `token <key>:<secret>` |
| `MAIL_MCP_URL` | Optional. The Outlook mail server's MCP endpoint for `outlook_mail_tools()` and `Mailbox`. Empty: `http://ms365-mail:8000/mcp`, the stack's mail server |
| `MS365_MAIL_API_KEY` | Required when an agent or a workflow step uses the Outlook mail server: the key it reads as `X-Api-Key`, the same value as `OPENWEBUI_MS365_MAIL_API_KEY` |
| Any other | The company's agents read the container's environment as they like |

Telemetry is off in two places, because Agno sends usage events unless both are off
(<https://docs.agno.com/telemetry.md>): `AgentOS(telemetry=False)` in `app/main.py`, and
`AGNO_TELEMETRY=false` in the `Dockerfile`.

## The company's agents

The company's agents live in its ERP app, and the ERP lists them in `hub_erp_agents`
([docs/erp-app/ai-agents.md](../docs/erp-app/ai-agents.md)). The AgentOS reads two things:

- `/srv/agno/agents.json`: the entries of `hub_erp_agents`, each whole with its `app`. The ERP checked them (`chat` is
  on one agent at most).
  `test/agents.json` is an example, and the ERP app's tests check it against the ERP's own shape. No file: an
  AgentOS with no agent.
- `/srv/agno/apps/<app>/agents/`: the `agents` package of each app, with an empty `/srv/agno/apps/<app>/__init__.py`,
  so `<app>.agents...` imports. The folder is on `sys.path`.

`app/company_agents.py` imports each entry's `module`. An `agent` entry's module sets `AGENT`, an Agno `Agent`; a
`workflow` entry's module sets `WORKFLOW`, an Agno `Workflow`. Its `id` is the entry's `name`, the name the ERP
calls. An entry with `items` also sets `ITEMS`, the workflow `<name>-items` that lists the inputs of a scheduled run
([docs/agno/erp-schedule.md](../docs/agno/erp-schedule.md)). Only these are served: a workflow's inner agents are not served alone. The image keeps its lock at
`/srv/agno/requirements.txt`, so a company's own packages install with it as constraints and cannot move Agno's
pins.

`hub_agno` (the package `hub_agno/`) holds only Hub Core's wiring; everything else in an agent file is Agno's
own. An agent imports every name from `hub_agno` itself (`from hub_agno import company_model, erp_tools`), so
the files inside may move:

- `model.py`: `company_model()`, the OpenAI-compatible servers of the ERP's AI Settings as one Agno model: each
  call asks them in order, through Agno's own fallback, with the Effort of the entry whose module made it.
  `model_servers.py` reads them every minute. An agent may use any other Agno model class the image has.
- `tools/`: Hub Core's built-in tools, one service per file. Each is the only code that names its service's
  address and key.
  - `tools/erp.py`: `erp_tools([...])`, the ERP's MCP tools, cut to the named tools, at `ERP_MCP_URL`, with
    the agent's own key, `ERPNEXT_AGENT_AUTH_<AGENT>`.
  - `tools/outlook_mail.py`: `outlook_mail_tools([...])`, the tools of Hub Core's Microsoft 365 mail server
    for Outlook ([ms365-mail-image/README.md](../ms365-mail-image/README.md)), cut to the named tools, at
    `MAIL_MCP_URL`. A Gmail tool would sit next to it, in its own file.
- `agent_key_tools.py`: `AgentKeyTools`, below. `mcp_call.py` and `types/`: the code-step client below.
- `fake_model.py`: `fake_model(*answers)`, for an agent's tests: a fake of the company's model, a server on
  `127.0.0.1` that answers each call that does not stream with the next of its answers, and the last one again after
  them. The test that `just agents new` writes runs its agent on it (`template/hub/README.md`, "The agents recipes").

A company's own tools live in its own `agents` package, as plain Agno toolkits, and an agent lists them next to
Hub Core's: `tools=[erp_tools([...]), order_notes_tools()]`.

An agent file never names an address or a key, so a key can only go to its own service. `erp_tools` is an
`AgentKeyTools`: MCP tools that send the `Authorization` header of one entry, on the handshake and on each run. The
loader knows only that rule, not the ERP. While it imports an entry's module, every `AgentKeyTools` that the import
makes belongs to that entry: on its agent, on an inner agent of its workflow, or in a code step. Its key variable is
the toolkit's key name and the entry's name, as Open WebUI's `agents.yaml` does
([docs/rust/setup/agent-headers.md](../docs/rust/setup/agent-headers.md)): `<NAME>_<AGENT>`, the name in upper case
with `-` as `_` (`ERPNEXT_AGENT_AUTH_MAIL_DRAFTER`). It stops, naming what is wrong, when:

- `agents.json` has a field the ERP does not write, one name twice, or two names that give one key variable
  (`mail-drafter` and `mail_drafter`);
- a module does not set `AGENT` or `WORKFLOW` as its kind says (and `ITEMS` with `items`), or an id is not the
  entry's name (`<name>-items` for `ITEMS`);
- an entry's agent or team has a keyed toolkit that another entry's import made: it would send that entry's key;
- a keyed toolkit was made after the imports, at run time: it has no entry's key;
- at start, an entry's key is not set.

## The Outlook mail server

`outlook_mail_tools` and `Mailbox` send the mail server's one key, `MS365_MAIL_API_KEY`, as `X-Api-Key`:
the key Open WebUI sends, copied into `AGNO_MS365_MAIL_API_KEY`. It is a shared key of the service, not an
agent's key, so the toolkit is a plain Agno `MCPTools` with a header provider
(<https://docs.agno.com/tools/mcp/dynamic-headers>), not an `AgentKeyTools`: the loader does not tie it to
one agent, and the start does not check its key. An import reads no key; each connection reads it. With no
key, Agno logs `Error calling header_provider: MS365_MAIL_API_KEY is not set` and the mail server refuses the
call. The server offers only the tools the company lists in `OPENWEBUI_MS365_MAIL_TOOLS` (empty: the
image's three).

The server is on the `mail` network of the `open-webui` app. A company whose agent or workflow uses it puts
the server on a network the `agno` container is on (its `edge` network), in its own compose override, as
for the ERP ([docs/erp-app/external-api.md](../docs/erp-app/external-api.md), "Mail server").

A workflow step that writes to the mailbox in code, with no agent, uses `Mailbox(address)`:

```python
mail = Mailbox("service@example.com")
try:
	await set_categories(mail, message_id, ["AI Drafted"])
	await move_message(mail, message_id, await folder_id(mail, "Completed"))
finally:
	await mail.aclose()
```

- `call(tool, arguments, shape)` adds the mailbox as `userId` and reads the tool's JSON answer as the
  caller's pydantic `shape`. The first call opens one MCP session; `aclose` ends it. Each session is one
  mail server process, so a step keeps one `Mailbox` for all its calls and closes it in its own task.
- `move_message`, `folder_id` (finds a top-level folder by its name, or makes it), `find_folder`,
  `get_categories` and `set_categories` (the email's Outlook labels; Microsoft replaces the whole list) take
  any object with that `call` (`Mail`), so a test passes a fake.
- A refused call, an answer of another shape, a server that does not answer and a missing key raise
  `CallError`. Its text names the tool or the key name, never the key.
- `mcp_client(url, headers, seconds)` and `call_tool(client, tool, arguments)` let a workflow step call a
  `hub_agno` toolkit's own server with that toolkit's own key, the same way: for example, a mail drafter's
  drawing step reads through its `erp_tools` toolkit's `url` and `authorization()`.

## Workflows

The ERP runs a workflow by its name ([docs/agno/erp-jobs.md](../docs/agno/erp-jobs.md)). With Agno's defaults, a step that fails runs 4 times, is
skipped, and the run still ends `COMPLETED`, so the ERP would take a failed run for a good one. The loader
stops, naming the workflow or the step, when:

- a step, also inside a `Steps`, `Loop`, `Parallel`, `Condition`, `Router` or nested workflow, is not written
  as `Step(..., max_retries=0, human_review=HumanReview(on_error="fail"))`, or sets `skip_on_failure`. A bare
  function or agent in a list of steps is refused too: Agno wraps it in a step with its defaults.

A workflow whose steps are one function has no step to check. The rest is the company's to keep:

- A cancel stops an agent step at its next model turn, but not a code step: no step whose late run harms
  anything.
- `input_schema` is a pydantic model with `extra="forbid"`, so a bad input stops with HTTP 400 before any
  step.
- The last step returns the answer as one dict or pydantic model.
- Inside a `Condition` or a `Router`, a step's error does not stop the steps after it. The ERP's client fails
  the call on any step with `success: false`, at any depth.

The ERP signs in with a job's run note, which may run that one workflow or agent and read and delete
sessions (to poll its run, and delete it at the end). `python -m app.check` prints each id.

## Ask AI

The AgentOS serves each agent of `agents.json` with Agno's AG-UI interface at `/ask/<name>/agui`. The ERP's Ask AI
chat posts each run there from the browser, through the ERP's nginx, with the run note the ERP signed for that run as
the sign-in, for the agents an admin opened to the person's roles
([docs/erp-app/ask-ai/agno.md](../docs/erp-app/ask-ai/agno.md)). The entry with `chat` is the agent the chat offers
first.

`app/ask_runs.py` checks each AG-UI run against its note before Agno runs it: a person's note for that agent, thread
and run id, made in the last 30 seconds, with no browser tool and no other user in the body, and a run id that has not
started yet. Anything else gets 403. It keeps the started run ids in memory, so the AgentOS runs as one process.

`app/run_note.py` keeps each request's note (the token Agno has verified, read as Agno reads it: the first
`Authorization` header, with or without `Bearer `) for that request, in
`hub_agno.RUN_NOTE`. `erp_tools` then sends it as `X-Hub-Run-Note` with each MCP call of that run, next to
the agent's own key, and the ERP checks it again. Another `AgentKeyTools` does not send it. A run with no
note (none today) sends the key alone.

The note's scope, `agents:run`, is Agno's scope for running any agent: Agno has none for one agent at its
AG-UI route. So a note can also run another agent through Agno's REST routes, which the browser cannot reach (nginx
passes on only the AG-UI route); that agent's ERP calls fail, because the note names the agent it was made for. A run note may not list agents or sessions (403). The chat's
old chats use a note with only `sessions:read`, and the ERP asks for the person's own sessions.

Each agent served over AG-UI names a new chat by its first question as the person typed it, without the page
reference Agno adds to it ([docs/erp-app/ask-ai/old-chats.md](../docs/erp-app/ask-ai/old-chats.md)).

## Commands

An import reads no key, so three commands need no database server, no ERP key, no ERP and no network:

- `python -m app.agent_keys [NAME]` prints `<agent> <NAME>_<AGENT>` for each entry with a toolkit of key
  name `NAME`, or of any key name without `NAME`: the same lines as `hub-agents agent-keys [NAME]`. Only
  these lines go to stdout.
- `python -m app.import_check` reads the imports of each app's `agents` package (below).
- `python -m app.check` imports every entry and builds the app, with a throwaway key and an in-memory database
  (Agno builds no app with no agent and no database), then prints one
  `agent <name>` or `workflow <name>` line each, the names the ERP calls.
- `python -m app.intent_check <folder> [--models <dir>]` checks an intent router's folder (`intents.yaml`,
  `templates/`, `docs/`, `prompt.md`, maybe `facts.yaml`, `channel/voice.md` and `channel/text.md`) and prints each
  problem: a template that is missing or
  uses a value nothing gives, a topic's doc or method that does not exist, a doc that names a tool its turn
  does not give, a slot check the router may not call, or a kind of agent turn with over 6,000 words of docs.
  With `--models` (the folder of `intent/` and maybe `yes_no/`), it also checks the models' labels. The router
  is in `hub_agno/intent/`: `intent_router(name, folder, models)` runs the same check and builds the router's
  workflow, and the loader serves its early route, `POST /workflows/<name>/intent`
  ([docs/agno/intent-router.md](../docs/agno/intent-router.md)). Nothing calls a router yet.
- `python -m app.intent_thresholds <folder> <model> <held_out.jsonl> [--write]` scores the sentences a model was not
  trained on with the router's own classifier, prints each intent's thresholds, and with `--write` puts them into
  the folder's `intents.yaml`. How a company trains and packs its models: `docs/agno/intent-models.md`.

A company stack runs them, and its agents' tests, with `just agents check` and `just agents test`.

## The import check

The image has no ERP code, so an agent must not import it. `python -m app.import_check` reads every
`import`, `from ... import` (a relative one resolved from its file) and `import_module` or `__import__` of a fixed
name in `/srv/agno/apps/<app>/agents/`, and runs none of them. It prints `<file>:<line> imports <name>: <why>` for
each import of `frappe`, `erpnext`, `hub_erp`, the app's own code outside its `agents` package, another app's code,
or a package the image does not have, and fails. A name built at run time it cannot see: that import fails at
`python -m app.check`.

## The build script

A company's Agno image is its own `erpnext/agno/Dockerfile`, which copier writes once and then leaves to the
company, as for the ERP's `erpnext/image/Dockerfile`. The real steps live here, in `scripts/hub-agno-agents`, on the
`PATH` of the image, so a Hub Core release changes them and the company file stays a few lines that call it:

- `hub-agno-agents export <empty folder> "<apps>"` runs in the ERP image, from the bench folder, with the script
  mounted from this image. It runs the ERP's `python -m hub_erp.ai_agents.export` for those apps.
- `hub-agno-agents install <folder>` takes that folder: `agents.json` and `apps/` go to `/srv/agno/`, read-only to
  the `agno` user, and the packages of `requirements.txt` install with `/srv/agno/requirements.txt` as
  constraints. It writes the image's packages, so it runs as root, once.
- `hub-agno-agents check` runs `python -m app.import_check` and `python -m app.check`. The company file runs it
  with no network, as `agno`.

The company adds its own lines around them, for example `COPY --from=<its model image> / /srv/agno/models/<name>/`.

## Build and test

```sh
docker build -f agno-image/Dockerfile -t ghcr.io/lateef-khan/hub-agno:local agno-image
agno-image/test/test.sh ghcr.io/lateef-khan/hub-agno:local
```

`test/test.sh` runs the image with a throwaway `pgvector/pgvector:pg16` on an internal Docker network, so
it needs no internet and no real key: it makes an Ed25519 key pair of its own as the ERP's. With no agents
folder, it checks that the start fails without `JWT_VERIFICATION_KEY` and names it, that `/health` is 200,
that `GET /agents` is 401 with no sign-in, a shared key or a note another key signed, 403 with a run note
(which may only run), and an empty list with a note of the read scope, that the `agno_*` tables are in the database, and that a span reaches a fake collector
at `/v1/traces` with the Basic sign-in. Then it mounts `test/agents.json` and `test/apps/`: the chat agent
`test-agent` with `company_model()` and `erp_tools(["get_document"])`, and the workflow `test-flow`, whose one step is
an inner agent with its own `erp_tools`, with a fake model (`test/fake_model.py`) and a fake ERP
(`test/fake_erp_mcp.py`) at `ERP_MCP_URL` and `ERP_URL`, whose model servers are a server that is down, then the fake
model. It checks that `app.agent_keys` lists both entries, `app.import_check`
passes and `app.check` passes and names `test-agent` and `test-flow`, all on no network; that
`hub-agno-agents install` stops when it does not run as root; that the company's starter Agno Dockerfile from the
template builds on the image, from a fake ERP image whose export (`test/fake_erp_export.py`) writes the test agents,
and serves them as `agno`; that a missing ERP key stops
the start and names it; and that an AG-UI run at `/ask/test-agent/agui` is 401 with no note, and with the note
streams the ERP tool's answer, after Agno read the model servers with its own key and went past the server that is down, the model is offered only `get_document`, every ERP call sends its entry's key, and the
tool call sends the note. With a
job's note it runs `test-flow` by its id, at once and in the background with a poll (an Ask AI note gets 403), deletes
each run's session, and each run's ERP call sends the job's note. The
release workflow runs it before it pushes; CI on a pull request does not build the image.

CI runs Ruff on the folder with the settings in `pyproject.toml`, and the unit tests of the loader and
`hub_agno` (`test/test_*.py`, and `test/intent/` on a made-up company's router folder and two tiny models that
`test/intent/models/make_models.py` writes) with `requirements.txt`. The Outlook mail tests run a fake of the mail server
(`test/fake_mail_mcp.py`) on `127.0.0.1`:

```sh
cd agno-image && python -m pytest test
```

## Bump Agno

1. Read Agno's release notes (<https://github.com/agno-agi/agno/releases>) for the versions in between.
2. Change the `agno[...]` pin in `requirements.in`. Pin each package there with `==`. Then rebuild
   `requirements.txt`, the whole tree pinned, in `agno-image/`:

   ```sh
   uv pip compile --python-version 3.13 --python-platform x86_64-manylinux_2_28 requirements.in -o requirements.txt
   ```

   `requirements.in` lists what the AgentOS needs: Agno's server with the extras `os`, `mcp` (the MCP client of
   `hub_agno`'s tools), `openai` (the client of `company_model`) and `agui` (the Ask AI agent's AG-UI interface); the
   Postgres driver of its `PostgresDb`; the OTLP/HTTP exporter of its traces, at the version of the
   `opentelemetry-sdk` that `agno[os]` brings; and the intent router's parts: ONNX Runtime, `tokenizers` and
   `numpy` for its classifier (no torch), `jinja2` for its templates and `pyyaml` for its files.
3. Change the `agno==` pin in `erp-app/hub_erp/pyproject.toml` to the same version: the ERP calls the AgentOS
   with Agno's own client, and CI's `scripts/check-agno-pin.sh` fails when the two differ.
4. Build the image and run `test/test.sh`.
5. Company agent files call Agno directly. In the release notes, list each Agno change that breaks one
   (Agno's v3 removed `MultiMCPTools`, for example). Each company's ERP build checks its agents after it takes the
   release. A major version also needs Agno's database migration (<https://docs.agno.com/other/v3-migration>).
