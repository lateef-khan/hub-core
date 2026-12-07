"""The Hub's AgentOS: Agno's server with no agent, its data in the Postgres database at AGNO_DATABASE_URL.

Agno has no auth by default and sends usage telemetry by default (https://docs.agno.com/telemetry.md), so
this app refuses to start without OS_SECURITY_KEY and turns telemetry off. Read agno-image/README.md.
"""

import os

from agno.db.postgres import PostgresDb
from agno.os import AgentOS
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


required_setting("OS_SECURITY_KEY", "the key every caller sends as `Authorization: Bearer <key>`")
database_url = required_setting("AGNO_DATABASE_URL", "the URL of its Postgres database")

# The settings read OS_SECURITY_KEY from the environment; the check above only makes it required.
agent_os = AgentOS(
	id="hub-agno",
	name="Hub AgentOS",
	db=PostgresDb(id="hub-agno-db", db_url=psycopg_url(database_url)),
	telemetry=False,
)
app = agent_os.get_app()
