# License: MIT
"""The names a job span may carry: the allow-list.

OpenTelemetry's naming guidance asks an application to prefix its own attributes with its application name, where
that name is reasonably unique and does not clash with a semantic convention namespace. Hub Core's own attributes
start with `PREFIX`. A company app that defines attributes of its own prefixes them with its own app name (for
example `acme.`), and lists them in its hooks.py under `HOOK` (docs/erp-app/job-events.md). The company itself is
named by the resource (`service.namespace`), never by an attribute name.

Only the keys listed here or under the hook reach the file. A key that is in neither is dropped.
"""

from opentelemetry.semconv.attributes.code_attributes import CODE_FUNCTION_NAME
from opentelemetry.semconv.attributes.error_attributes import ERROR_TYPE

# The one place Hub Core's own prefix is written.
PREFIX = "hub_core."
# The site the job ran for. A bench serves many sites, and one worker runs jobs of each.
SITE = f"{PREFIX}site"

# Under this key a span name maps to the attributes every span may carry.
EVERY_SPAN = "*"

# Hub Core's own allow-list: a span name (from `job_span`) to the attribute keys it may carry. Semantic convention
# keys come from `opentelemetry-semantic-conventions` where one is stable; a model call uses the `gen_ai.*` keys of
# OpenTelemetry's GenAI conventions.
ATTRIBUTES: dict[str, frozenset[str]] = {
	EVERY_SPAN: frozenset({CODE_FUNCTION_NAME, ERROR_TYPE, SITE}),
}

# The hooks.py key under which an app adds `{span name: [attribute keys]}` to the allow-list.
HOOK = "hub_erp_job_span_attributes"
