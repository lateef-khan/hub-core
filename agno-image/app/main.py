"""The Hub's AgentOS: Agno's server with no agent, its data in the Postgres database at AGNO_DATABASE_URL.

Agno has no auth by default and sends usage telemetry by default (https://docs.agno.com/telemetry.md), so
this app refuses to start without OS_SECURITY_KEY and turns telemetry off. Its traces go over OTLP/HTTP when
OTEL_EXPORTER_OTLP_ENDPOINT is set, like the Hub's other apps. Read agno-image/README.md.
"""

import base64
import os

from agno.db.postgres import PostgresDb
from agno.os import AgentOS
from openinference.instrumentation.agno import AgnoInstrumentor
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy.engine import make_url


def required_setting(name: str, what: str) -> str:
	"""Return the environment variable, or stop the start with a message that names it."""
	value = os.environ.get(name, "").strip()

	if not value:
		raise SystemExit(f"{name} is not set. The Hub's AgentOS needs it: {what}.")

	return value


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


required_setting("OS_SECURITY_KEY", "the key every caller sends as `Authorization: Bearer <key>`")
database_url = required_setting("AGNO_DATABASE_URL", "the URL of its Postgres database")

otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()

if otlp_endpoint:
	send_traces(
		otlp_endpoint,
		os.environ.get("OTEL_BASIC_AUTH_USERNAME", ""),
		os.environ.get("OTEL_BASIC_AUTH_PASSWORD", ""),
	)

# The settings read OS_SECURITY_KEY from the environment; the check above only makes it required.
agent_os = AgentOS(
	id="hub-agno",
	name="Hub AgentOS",
	db=PostgresDb(id="hub-agno-db", db_url=psycopg_url(database_url)),
	telemetry=False,
)
app = agent_os.get_app()
