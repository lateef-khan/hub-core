# License: MIT
"""The names a job run's and an API call's spans carry, and the allow-list of an item's attributes.

OpenTelemetry's naming guidance asks an application to prefix its own attributes with its application name, where
that name is reasonably unique and does not clash with a semantic convention namespace. Hub Core's own attributes
start with `PREFIX`. A company app that defines attributes of its own prefixes them with its own app name (for
example `acme.`), and lists them in its hooks.py under `HOOK` (docs/erp-app/traces.md). The company itself is
named by the resource (`service.namespace`), never by an attribute name.

Only the item keys listed here or under the hook reach the monitor log. A key that is in neither is dropped.
"""

# The one place Hub Core's own prefix is written.
PREFIX = "hub_core."

# OpenTelemetry semantic convention keys (semantic-conventions v1.45.0, all stable).
CODE_FUNCTION_NAME = "code.function.name"
ERROR_TYPE = "error.type"
HTTP_REQUEST_METHOD = "http.request.method"
HTTP_ROUTE = "http.route"
HTTP_RESPONSE_STATUS_CODE = "http.response.status_code"
HTTP_RESPONSE_BODY_SIZE = "http.response.body.size"

# Hub Core's own keys on a job run's span (convert.py).
SITE = f"{PREFIX}site"
# How long the job waited in its queue before it started, in microseconds (the monitor's `job.wait`).
JOB_WAIT = f"{PREFIX}job.wait_us"
# True for a job the scheduler started.
JOB_SCHEDULED = f"{PREFIX}job.scheduled"

# Hub Core's own keys on an API call's span (calls.py, convert.py).
# How the caller signed in, from the request's headers only: `token`, `bearer`, `basic`, `session` or `guest`.
REQUEST_AUTH = f"{PREFIX}request.auth"
# The framework's own id of the request (the monitor's uuid), the `trace_id` of the request's Error Log.
REQUEST_ID = f"{PREFIX}request_id"

# The key of a request's monitor line that holds how the caller signed in (calls.py, `note_auth`).
AUTH_KEY = "hub_core_auth"

# The key of a job's or a call's monitor line that holds its items.
ITEMS_KEY = "hub_core_items"

# Under this key a span name maps to the attributes every item may carry.
EVERY_SPAN = "*"

# Hub Core's own allow-list: an item name (from `record_item`) to the attribute keys it may carry. A semantic convention
# key is used where one applies; a model call uses the `gen_ai.*` keys of OpenTelemetry's GenAI conventions.
ATTRIBUTES: dict[str, frozenset[str]] = {
	EVERY_SPAN: frozenset({ERROR_TYPE}),
}

# The hooks.py key under which an app adds `{item name: [attribute keys]}` to the allow-list.
HOOK = "hub_erp_span_attributes"
# The old name of `HOOK`, still read. SpiritAI still sets it.
OLD_HOOK = "hub_erp_job_span_attributes"

# The hooks.py key under which an app lists the API methods whose calls are recorded however the caller signed in (calls.py):
# a list of method names or name prefixes, such as `["acme_custom.api."]`.
RECORDED_METHODS_HOOK = "hub_erp_recorded_methods"
