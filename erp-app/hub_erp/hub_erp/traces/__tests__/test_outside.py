import json
from unittest import mock

import pytest

from hub_erp.traces import outside, outside_log, privacy

SITE = "erp"
TRACE = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
REMOTE_TRACE = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


class Refused(Exception):
	http_status_code = 0


class ValidationError(Refused):
	"""The framework's `frappe.ValidationError` (frappe/exceptions.py)."""

	http_status_code = 417


class ServiceUnavailableError(Refused):
	"""The framework's `frappe.ServiceUnavailableError` (frappe/exceptions.py)."""

	http_status_code = 503


def _throw(message, exc):
	raise exc(message)


def _value(value):
	return {"key": value[0], "value": value[1]}


def _span(attributes=(), **changes):
	span = {
		"traceId": TRACE,
		"spanId": "1111111111111111",
		"name": "GET /health",
		"kind": 2,
		"startTimeUnixNano": "1796637600000000000",
		"endTimeUnixNano": "1796637600250000000",
		"attributes": [{"key": key, "value": {"stringValue": value}} for key, value in attributes],
	}
	span.update(changes)
	return span


REQUEST = {
	"resourceSpans": [
		{
			"resource": {
				"attributes": [
					_value(("service.name", {"stringValue": "shop-api"})),
					_value(("service.namespace", {"stringValue": "acme"})),
					_value(("deployment.environment.name", {"stringValue": "prod"})),
					_value(("telemetry.sdk.language", {"stringValue": "rust"})),
					_value(("host.name", {"stringValue": "janes-laptop"})),
				]
			},
			"scopeSpans": [
				{
					"scope": {
						"name": "shop.http",
						"version": "1.2.0",
						"attributes": [_value(("x", {"intValue": "1"}))],
					},
					"spans": [
						{
							"traceId": TRACE.upper(),
							"spanId": "1111111111111111",
							"parentSpanId": "",
							"name": "POST /orders",
							"kind": 2,
							"startTimeUnixNano": "1796637600000000000",
							"endTimeUnixNano": "1796637600250000000",
							"traceState": "vendor=secret",
							"flags": 257,
							"attributes": [
								_value(("http.request.method", {"stringValue": "POST"})),
								_value(("http.route", {"stringValue": "/orders"})),
								_value(("http.response.status_code", {"intValue": "500"})),
								_value(("user.email", {"stringValue": "jane@example.com"})),
								_value(("url.full", {"stringValue": "https://shop.test/orders?card=4242"})),
								_value(("app.tags", {"arrayValue": {"values": [{"stringValue": "a"}]}})),
								_value(("app.note", {"stringValue": "n" * 300})),
								_value(("acme.order.state", {"stringValue": "paid"})),
							],
							"events": [
								{
									"timeUnixNano": "1796637600200000000",
									"name": "exception",
									"attributes": [
										_value(("exception.type", {"stringValue": "OrderError"})),
										_value(
											(
												"exception.message",
												{"stringValue": "no card for jane@example.com"},
											)
										),
										_value(("exception.stacktrace", {"stringValue": "Traceback ..."})),
									],
								},
								{
									"timeUnixNano": "1796637600100000000",
									"name": "cache miss",
									"attributes": [],
								},
							],
							"links": [
								{
									"traceId": REMOTE_TRACE,
									"spanId": "3333333333333333",
									"traceState": "vendor=secret",
									"attributes": [_value(("note", {"stringValue": "x"}))],
								}
							],
							"status": {"code": 2, "message": "card of jane@example.com declined"},
						},
						{
							"traceId": TRACE,
							"spanId": "2222222222222222",
							"parentSpanId": "1111111111111111",
							"name": "INSERT shop.orders",
							"kind": 3,
							"startTimeUnixNano": "1796637600010000000",
							"endTimeUnixNano": "1796637600020000000",
							"attributes": [
								_value(("db.system.name", {"stringValue": "postgresql"})),
								_value(("db.query.text", {"stringValue": "INSERT ... 'jane@example.com'"})),
								_value(("db.response.returned_rows", {"intValue": 1})),
							],
							"status": {},
						},
						{
							"traceId": REMOTE_TRACE,
							"spanId": "4444444444444444",
							"parentSpanId": "5555555555555555",
							"name": "send to jane@example.com",
							"kind": 5,
							"startTimeUnixNano": "1796637601000000000",
							"endTimeUnixNano": "1796637602000000000",
						},
					],
				},
				{"scope": {"name": "empty"}, "spans": []},
			],
		}
	]
}


@pytest.fixture
def frappe(tmp_path):
	"""The method as the framework calls it for the trace sender, on a site whose logs are in `tmp_path`. An app's
	hook allows `acme.order.state` on every span."""
	hooks = {"hub_erp_span_attributes": {"*": ["acme.order.state"]}}
	with (
		mock.patch.object(outside, "frappe") as frappe,
		mock.patch.object(privacy, "frappe") as privacy_frappe,
		mock.patch.object(outside_log, "log_file", return_value=str(tmp_path / "monitor.json.log")),
	):
		frappe.local.site = SITE
		frappe.throw.side_effect = _throw
		frappe.ValidationError = ValidationError
		frappe.ServiceUnavailableError = ServiceUnavailableError
		privacy_frappe.get_hooks.side_effect = lambda key: hooks.get(key)
		yield frappe


def _post(frappe, body):
	frappe.request.get_data.return_value = body if isinstance(body, bytes) else json.dumps(body).encode()
	return outside.receive()


def _logged(tmp_path):
	path = tmp_path / "otlp" / f"{SITE}.json.log"
	return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_a_good_request_is_one_line_of_the_sites_log_with_only_what_the_privacy_rules_keep(frappe, tmp_path):
	_post(frappe, REQUEST)

	assert _logged(tmp_path) == [
		{
			"resourceSpans": [
				{
					"resource": {
						"attributes": [
							{"key": "service.name", "value": {"stringValue": "shop-api"}},
							{"key": "service.namespace", "value": {"stringValue": "acme"}},
							{"key": "deployment.environment.name", "value": {"stringValue": "prod"}},
							{"key": "telemetry.sdk.language", "value": {"stringValue": "rust"}},
						]
					},
					"scopeSpans": [
						{
							"scope": {"name": "shop.http", "version": "1.2.0"},
							"spans": [
								{
									"traceId": TRACE,
									"spanId": "1111111111111111",
									"name": "POST /orders",
									"kind": 2,
									"startTimeUnixNano": "1796637600000000000",
									"endTimeUnixNano": "1796637600250000000",
									"attributes": [
										{"key": "http.request.method", "value": {"stringValue": "POST"}},
										{"key": "http.route", "value": {"stringValue": "/orders"}},
										{"key": "http.response.status_code", "value": {"intValue": "500"}},
										{"key": "acme.order.state", "value": {"stringValue": "paid"}},
									],
									"status": {"code": 2},
									"events": [
										{
											"timeUnixNano": "1796637600200000000",
											"name": "exception",
											"attributes": [
												{
													"key": "exception.type",
													"value": {"stringValue": "OrderError"},
												}
											],
										}
									],
									"links": [{"traceId": REMOTE_TRACE, "spanId": "3333333333333333"}],
								},
								{
									"traceId": TRACE,
									"spanId": "2222222222222222",
									"parentSpanId": "1111111111111111",
									"name": "INSERT shop.orders",
									"kind": 3,
									"startTimeUnixNano": "1796637600010000000",
									"endTimeUnixNano": "1796637600020000000",
									"attributes": [
										{"key": "db.system.name", "value": {"stringValue": "postgresql"}}
									],
									"status": {},
								},
								{
									"traceId": REMOTE_TRACE,
									"spanId": "4444444444444444",
									"parentSpanId": "5555555555555555",
									"name": "unnamed span",
									"kind": 5,
									"startTimeUnixNano": "1796637601000000000",
									"endTimeUnixNano": "1796637602000000000",
									"attributes": [],
									"status": {},
								},
							],
						}
					],
				}
			]
		}
	]


def test_a_text_is_cut_to_128_characters_when_its_key_is_allowed(frappe, tmp_path):
	long = {
		"resourceSpans": [{"scopeSpans": [{"spans": [_span(attributes=[("http.route", "/" + "r" * 300)])]}]}]
	}

	_post(frappe, long)

	(route,) = _logged(tmp_path)[0]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]
	assert route == {"key": "http.route", "value": {"stringValue": "/" + "r" * 127}}


def test_an_outside_span_never_takes_the_erps_own_scope(frappe, tmp_path):
	posing = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "hub_erp.traces"}, "spans": [_span()]}]}]}

	_post(frappe, posing)

	assert _logged(tmp_path)[0]["resourceSpans"][0]["scopeSpans"][0]["scope"] == {"name": "", "version": ""}


@pytest.mark.parametrize(
	"body",
	[
		b"not json",
		b"[]",
		{"resourceSpans": [{"scopeSpans": [{"spans": [_span(traceId="1234")]}]}]},
		{"resourceSpans": [{"scopeSpans": [{"spans": [_span(spanId="zzzzzzzzzzzzzzzz")]}]}]},
		{"resourceSpans": [{"scopeSpans": [{"spans": [_span(startTimeUnixNano="yesterday")]}]}]},
		{"resourceSpans": [{"scopeSpans": [{"spans": [_span(kind=9)]}]}]},
	],
)
def test_a_body_that_is_not_an_otlp_json_trace_request_is_refused_for_good_and_nothing_is_written(
	frappe, tmp_path, body
):
	with pytest.raises(ValidationError) as refused:
		_post(frappe, body)

	assert refused.value.http_status_code == 417
	assert _logged(tmp_path) == []


def test_a_body_past_8_mb_is_refused_as_too_large_and_nothing_is_written(frappe, tmp_path):
	with pytest.raises(outside.TooLarge) as refused:
		_post(frappe, b"{" + b" " * (8 * 1024 * 1024) + b"}")

	assert refused.value.http_status_code == 413
	assert _logged(tmp_path) == []


def test_past_the_cap_the_log_answers_503_so_alloy_sends_the_batch_again_later(frappe, tmp_path):
	_post(frappe, REQUEST)

	with mock.patch.object(outside_log, "CAP_BYTES", 1), pytest.raises(ServiceUnavailableError) as refused:
		_post(frappe, REQUEST)

	assert refused.value.http_status_code == 503
	assert len(_logged(tmp_path)) == 1


def test_a_caller_without_the_trace_senders_role_is_refused(frappe, tmp_path):
	frappe.only_for.side_effect = PermissionError

	with pytest.raises(PermissionError):
		_post(frappe, REQUEST)

	frappe.only_for.assert_called_once_with("Hub Trace Sender")
	assert _logged(tmp_path) == []


def test_a_request_with_no_span_writes_nothing(frappe, tmp_path):
	_post(frappe, {"resourceSpans": [{"scopeSpans": [{"spans": []}]}]})

	assert _logged(tmp_path) == []
