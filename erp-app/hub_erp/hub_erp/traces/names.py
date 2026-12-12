"""The names a job run's and an API call's spans carry, and the allow-lists of an item's and an outside span's attributes.

OpenTelemetry's naming guidance asks an application to prefix its own attributes with its application name, where
that name is reasonably unique and does not clash with a semantic convention namespace. Hub Core's own attributes
start with `PREFIX`. A company app that defines attributes of its own prefixes them with its own app name (for
example `acme.`), and lists them in its hooks.py under `HOOK` (docs/erp-app/traces.md). The company itself is
named by the resource (`service.namespace`), never by an attribute name.

Only the item keys listed here or under the hook reach the monitor log. A key that is in neither is dropped. An outside
span (outside.py) keeps the keys of `OUTSIDE_ATTRIBUTES` and of the same hook.
"""

PREFIX = "hub_core."

CODE_FUNCTION_NAME = "code.function.name"
ERROR_TYPE = "error.type"
HTTP_REQUEST_METHOD = "http.request.method"
HTTP_ROUTE = "http.route"
HTTP_RESPONSE_STATUS_CODE = "http.response.status_code"
HTTP_RESPONSE_BODY_SIZE = "http.response.body.size"

SITE = f"{PREFIX}site"
JOB_WAIT = f"{PREFIX}job.wait_us"
JOB_SCHEDULED = f"{PREFIX}job.scheduled"

REQUEST_AUTH = f"{PREFIX}request.auth"
REQUEST_ID = f"{PREFIX}request_id"

AUTH_KEY = "hub_core_auth"

ITEMS_KEY = "hub_core_items"

EVERY_SPAN = "*"

ATTRIBUTES: dict[str, frozenset[str]] = {
	EVERY_SPAN: frozenset({ERROR_TYPE}),
}

OUTSIDE_ATTRIBUTES: frozenset[str] = frozenset(
	{
		CODE_FUNCTION_NAME,
		ERROR_TYPE,
		HTTP_REQUEST_METHOD,
		HTTP_ROUTE,
		HTTP_RESPONSE_STATUS_CODE,
		HTTP_RESPONSE_BODY_SIZE,
		"db.system.name",
		"db.operation.name",
		"db.collection.name",
		"messaging.system",
		"messaging.operation.name",
		"messaging.destination.name",
		"rpc.system",
		"rpc.service",
		"rpc.method",
		"gen_ai.operation.name",
		"gen_ai.provider.name",
		"gen_ai.request.model",
		"gen_ai.response.model",
		"gen_ai.usage.input_tokens",
		"gen_ai.usage.output_tokens",
		"gen_ai.tool.name",
		"gen_ai.agent.name",
		f"{PREFIX}router.name",
		f"{PREFIX}router.channel",
		f"{PREFIX}router.intent",
		f"{PREFIX}router.score",
		f"{PREFIX}router.route",
		f"{PREFIX}router.first_turn",
		f"{PREFIX}router.transfer.department",
		f"{PREFIX}router.transfer.by",
		f"{PREFIX}router.unclear",
		f"{PREFIX}router.first_words_seconds",
		f"{PREFIX}router.turn_seconds",
	}
)
OUTSIDE_RESOURCE_PREFIXES = ("service.", "telemetry.sdk.")
DEPLOYMENT_ENVIRONMENT_NAME = "deployment.environment.name"
EXCEPTION_EVENT = "exception"
EXCEPTION_TYPE = "exception.type"

RECEIVE_METHOD = "hub_erp.traces.receive"

HOOK = "hub_erp_span_attributes"
OLD_HOOK = "hub_erp_job_span_attributes"

RECORDED_METHODS_HOOK = "hub_erp_recorded_methods"
