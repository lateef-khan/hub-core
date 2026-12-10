"""The Hub's AgentOS: Agno's server with the company's agents (app/company_agents.py), its data in the Postgres
database at AGNO_DATABASE_URL.

Agno has no auth by default and sends usage telemetry by default (https://docs.agno.com/telemetry.md), so
this app refuses to start without JWT_VERIFICATION_KEY, the ERP's public key, and turns telemetry off: every call
but the public ones signs in with a run note the ERP signed, or the Hub program signed when
PROGRAM_JWT_VERIFICATION_KEY holds the program's public key. With ERP_SIGNING_KEY it reads the company's model
servers from the ERP every minute. An AG-UI run starts only as the run its note names (app/ask_runs.py). Its traces go
over OTLP/HTTP when OTEL_EXPORTER_OTLP_ENDPOINT is set, like the Hub's other apps. Read agno-image/README.md.
"""

import base64
import os

from agno.db.postgres import PostgresDb
from openinference.instrumentation.agno import AgnoInstrumentor
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy.engine import make_url

from app.ask_runs import check_ask_runs
from app.company_agents import APPS_DIR, MANIFEST, build_agent_os, give_agent_keys, load
from app.run_note import keep_run_note, verification_keys
from hub_agno import required_setting
from hub_agno.model_servers import ERP_URL, signing_key, start_reading


def psycopg_url(url: str) -> str:
	"""Return the database URL with the psycopg driver, which is the one installed.

	The company's database URLs are `postgres://`; SQLAlchemy needs the driver in the name.
	"""
	return make_url(url).set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


def send_traces(endpoint: str, username: str, password: str) -> None:
	"""Send the agents' traces to the OTLP/HTTP collector at endpoint, with a Basic sign-in when one is given.

	The names are the ones Open WebUI and the hub program read (rust/crates/settings/src/telemetry/mod.rs), so
	one compose block serves every app. The service name comes from OTEL_SERVICE_NAME.
	"""
	headers = {}

	if username or password:
		token = base64.b64encode(f"{username}:{password}".encode()).decode()
		headers["Authorization"] = f"Basic {token}"

	provider = TracerProvider()
	provider.add_span_processor(
		BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces", headers=headers))
	)
	trace.set_tracer_provider(provider)
	AgnoInstrumentor().instrument(tracer_provider=provider)


erp_key = required_setting(
	"JWT_VERIFICATION_KEY",
	"the ERP's public key, which checks the run note every caller signs in with (`just erpnext setup` writes it)",
)
database_url = required_setting("AGNO_DATABASE_URL", "the URL of its Postgres database")

otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()

if otlp_endpoint:
	send_traces(
		otlp_endpoint,
		os.environ.get("OTEL_BASIC_AUTH_USERNAME", ""),
		os.environ.get("OTEL_BASIC_AUTH_PASSWORD", ""),
	)

signing_seed = os.environ.get("ERP_SIGNING_KEY", "").strip()

if signing_seed:
	start_reading(os.environ.get("ERP_URL", "").strip() or ERP_URL, signing_key(signing_seed))

company = load(MANIFEST, APPS_DIR)
give_agent_keys(company, os.environ)

keys = verification_keys(erp_key, os.environ)
agent_os = build_agent_os(company, PostgresDb(id="hub-agno-db", db_url=psycopg_url(database_url)), keys)
app = keep_run_note(check_ask_runs(agent_os.get_app(), keys))
