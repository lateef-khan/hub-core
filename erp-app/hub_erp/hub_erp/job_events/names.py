# License: MIT
"""The names a job's spans carry, and the allow-list of a job item's attributes.

OpenTelemetry's naming guidance asks an application to prefix its own attributes with its application name, where
that name is reasonably unique and does not clash with a semantic convention namespace. Hub Core's own attributes
start with `PREFIX`. A company app that defines attributes of its own prefixes them with its own app name (for
example `acme.`), and lists them in its hooks.py under `HOOK` (docs/erp-app/job-events.md). The company itself is
named by the resource (`service.namespace`), never by an attribute name.

Only the item keys listed here or under the hook reach the monitor log. A key that is in neither is dropped.
"""

# The one place Hub Core's own prefix is written.
PREFIX = "hub_core."

# OpenTelemetry semantic convention keys (semantic-conventions v1.45.0, both stable).
CODE_FUNCTION_NAME = "code.function.name"
ERROR_TYPE = "error.type"

# Hub Core's own keys on a job run's span (convert.py).
SITE = f"{PREFIX}site"
# How long the job waited in its queue before it started, in microseconds (the monitor's `job.wait`).
JOB_WAIT = f"{PREFIX}job.wait_us"
# True for a job the scheduler started.
JOB_SCHEDULED = f"{PREFIX}job.scheduled"
# The items past the cap of one job run (items.py), not recorded.
ITEMS_DROPPED = f"{PREFIX}job.items_dropped"

# The keys of the job's monitor line that hold its items and the items past the cap.
ITEMS_KEY = "hub_core_items"
ITEMS_DROPPED_KEY = "hub_core_items_dropped"

# Under this key a span name maps to the attributes every item may carry.
EVERY_SPAN = "*"

# Hub Core's own allow-list: an item name (from `job_item`) to the attribute keys it may carry. A semantic convention
# key is used where one applies; a model call uses the `gen_ai.*` keys of OpenTelemetry's GenAI conventions.
ATTRIBUTES: dict[str, frozenset[str]] = {
	EVERY_SPAN: frozenset({ERROR_TYPE}),
}

# The hooks.py key under which an app adds `{item name: [attribute keys]}` to the allow-list.
HOOK = "hub_erp_job_span_attributes"
