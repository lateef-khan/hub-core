# agno-image: the Hub's AgentOS

Agno's AgentOS server (<https://docs.agno.com/>), a FastAPI app on port 7777, with no agent. It keeps its
data (sessions, runs, memory, traces) in `agno_*` tables in the Postgres database at `AGNO_DATABASE_URL`.
It has no company input, so the release workflow pushes it as `ghcr.io/lateef-khan/hub-agno:<version>`.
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

Telemetry is off in two places, because Agno sends usage events unless both are off
(<https://docs.agno.com/telemetry.md>): `AgentOS(telemetry=False)` in `app/main.py`, and
`AGNO_TELEMETRY=false` in the `Dockerfile`.

## Build and test

```sh
docker build -f agno-image/Dockerfile -t ghcr.io/lateef-khan/hub-agno:local agno-image
agno-image/test/test.sh ghcr.io/lateef-khan/hub-agno:local
```

`test/test.sh` runs the image with a throwaway `pgvector/pgvector:pg16` on an internal Docker network, so
it needs no internet and no real key. It checks that the start fails without `OS_SECURITY_KEY` and names
it, that `/health` is 200, that `GET /agents` is 401 without the key and an empty list with it, and that
the `agno_*` tables are in the database, and that a span reaches a fake collector at `/v1/traces` with the
Basic sign-in. The release workflow runs it before it pushes; CI on a pull
request does not build the image. CI runs Ruff on `app/` with the settings in `pyproject.toml`.

## Bump Agno

1. Read Agno's release notes (<https://github.com/agno-agi/agno/releases>) for the versions in between.
2. Change the `agno[os]` pin in `requirements.in`, then rebuild `requirements.txt` with the command at
   the top of `requirements.in`.
3. Build the image and run `test/test.sh`.
