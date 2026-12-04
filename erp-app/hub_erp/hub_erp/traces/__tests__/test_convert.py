# License: MIT

import json

import pytest

from hub_erp.traces.convert import convert

RESOURCE = {"service.name": "hub-erp", "service.namespace": "acme"}
UUID = "5b1c3e0a-9f2d-4c6b-8a1e-2f3d4c5b6a7e"


def _line(**changes):
	"""A job line as the framework's monitor writes it (frappe/monitor.py, version-16)."""
	line = {
		"duration": 1500000,
		"job": {"method": "hub_erp.coverage.restamp_all", "scheduled": True, "wait": 4200},
		"job_id": "abc",
		"site": "erp",
		# As Frappe v16.54.0's Monitor.store writes it: `str` of an aware UTC datetime.
		"timestamp": "2026-12-02 22:00:00.250000+00:00",
		"transaction_type": "job",
		"uuid": UUID,
	}
	line.update(changes)
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


def _call(request=None, **changes):
	"""A request line as the framework's monitor writes it (frappe/monitor.py v16.54.0, `Monitor.dump`), with the IP
	address of the caller and the rate limiter's counter, and the sign-in kind Hub Core's `before_request` hook adds."""
	line = {
		"app": "frappe",
		"duration": 420000,
		"hub_core_auth": "token",
		"request": {
			"counter": 3,
			"ip": "203.0.113.9",
			"method": "POST",
			"path": "/api/method/acme_custom.api.orders",
			"response_length": 312,
			"status_code": 200,
			**(request or {}),
		},
		"site": "erp",
		"timestamp": "2026-12-02 22:00:00.250000+00:00",
		"transaction_type": "request",
		"uuid": "0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b",
	}
	line.update(changes)
	return json.dumps(line, sort_keys=True, separators=(",", ":"))


def _spans(request):
	(resource_spans,) = request["resourceSpans"]
	(scope_spans,) = resource_spans["scopeSpans"]
	return scope_spans["spans"]


def _attributes(span):
	return {item["key"]: item["value"] for item in span["attributes"]}


def test_a_job_line_is_one_otlp_request_with_the_job_run_as_its_root_span():
	(request,) = convert([_line()], RESOURCE)
	(run,) = _spans(request)

	assert request["resourceSpans"][0]["resource"]["attributes"] == [
		{"key": "service.name", "value": {"stringValue": "hub-erp"}},
		{"key": "service.namespace", "value": {"stringValue": "acme"}},
	]
	assert request["resourceSpans"][0]["scopeSpans"][0]["scope"]["name"] == "hub_erp.traces"
	# OTLP JSON: a 16-byte trace id and an 8-byte span id in hex, enums as integers, 64-bit integers as strings.
	assert run["traceId"] == "5b1c3e0a9f2d4c6b8a1e2f3d4c5b6a7e"
	assert len(run["spanId"]) == 16 and int(run["spanId"], 16) >= 0
	assert "parentSpanId" not in run
	assert run["name"] == "hub_erp.coverage.restamp_all"
	# A job takes its work from a queue: OpenTelemetry's CONSUMER kind.
	assert run["kind"] == 5
	# 2026-12-02 22:00:00 UTC is 1796248800 (date -u), plus 0.25 s; the run took 1.5 s.
	assert run["startTimeUnixNano"] == "1796248800250000000"
	assert run["endTimeUnixNano"] == "1796248801750000000"
	# No exception in the line: the run's status is left unset, never OK.
	assert run["status"] == {}
	assert _attributes(run) == {
		"code.function.name": {"stringValue": "hub_erp.coverage.restamp_all"},
		"hub_core.site": {"stringValue": "erp"},
		"hub_core.job.wait_us": {"intValue": "4200"},
		"hub_core.job.scheduled": {"boolValue": True},
	}


def test_a_failed_job_is_an_error_span_with_the_error_type():
	(request,) = convert([_line(exception="ValidationError")], RESOURCE)
	(run,) = _spans(request)

	assert run["status"] == {"code": 2}
	assert _attributes(run)["error.type"] == {"stringValue": "ValidationError"}


def test_each_item_is_a_child_span_of_the_job_run():
	items = [
		{
			"name": "acme_custom.mail.draft_reply",
			"start": 1796248800300000000,
			"end": 1796248800400000000,
			"status": "OK",
			"attributes": {"acme.outcome": "drafted"},
		},
		{
			"name": "acme_custom.mail.draft_reply",
			"start": 1796248800500000000,
			"end": 1796248800600000000,
			"status": "ERROR",
			"attributes": {"error.type": "TimeoutError"},
		},
		# An item the line was written during has no end: it ends with the run.
		{"name": "acme_custom.mail.draft_reply", "start": 1796248800700000000, "attributes": {}},
	]
	(request,) = convert([_line(hub_core_items=items)], RESOURCE)
	run, done, failed, open_item = _spans(request)

	assert {done["parentSpanId"], failed["parentSpanId"], open_item["parentSpanId"]} == {run["spanId"]}
	assert {done["traceId"], failed["traceId"], open_item["traceId"]} == {run["traceId"]}
	assert len({run["spanId"], done["spanId"], failed["spanId"], open_item["spanId"]}) == 4
	assert done["name"] == "acme_custom.mail.draft_reply"
	assert (done["startTimeUnixNano"], done["endTimeUnixNano"]) == (
		"1796248800300000000",
		"1796248800400000000",
	)
	assert done["status"] == {"code": 1} and _attributes(done) == {"acme.outcome": {"stringValue": "drafted"}}
	assert failed["status"] == {"code": 2} and _attributes(failed) == {
		"error.type": {"stringValue": "TimeoutError"}
	}
	assert open_item["endTimeUnixNano"] == run["endTimeUnixNano"]
	assert open_item["status"] == {}


@pytest.mark.parametrize(
	("timestamp", "start"),
	[
		# v16.54.0 leaves out the fraction when it is 0.
		("2026-12-02 22:00:00+00:00", "1796248800000000000"),
		# Newer version-16 frappe writes the UTC time with no offset.
		("2026-12-02 22:00:00.250000", "1796248800250000000"),
	],
)
def test_the_run_starts_at_the_lines_utc_timestamp_in_either_framework_form(timestamp, start):
	(request,) = convert([_line(timestamp=timestamp)], RESOURCE)

	assert _spans(request)[0]["startTimeUnixNano"] == start


def test_converting_a_line_again_gives_the_same_spans():
	items = [{"name": "acme_custom.mail.draft_reply", "start": 1, "end": 2, "status": "OK", "attributes": {}}]

	first = list(convert([_line(hub_core_items=items)], RESOURCE))
	again = list(convert([_line(hub_core_items=items)], RESOURCE))

	assert first == again


def test_a_call_with_an_api_key_is_a_server_span_with_the_http_attributes_and_never_the_callers_ip():
	(request,) = convert([_call()], RESOURCE, listed=())
	(call,) = _spans(request)

	assert call["name"] == "POST /api/method/acme_custom.api.orders"
	# A call is OpenTelemetry's SERVER kind; a 200 leaves its status unset.
	assert call["kind"] == 2
	assert call["status"] == {}
	assert "parentSpanId" not in call
	# 2026-12-02 22:00:00.25 UTC is 1796248800.25 (date -u); the call took 0.42 s.
	assert (call["startTimeUnixNano"], call["endTimeUnixNano"]) == (
		"1796248800250000000",
		"1796248800670000000",
	)
	assert _attributes(call) == {
		"code.function.name": {"stringValue": "acme_custom.api.orders"},
		"http.request.method": {"stringValue": "POST"},
		"http.route": {"stringValue": "/api/method/acme_custom.api.orders"},
		"http.response.status_code": {"intValue": "200"},
		"http.response.body.size": {"intValue": "312"},
		"hub_core.site": {"stringValue": "erp"},
		"hub_core.request.auth": {"stringValue": "token"},
		"hub_core.request_id": {"stringValue": "0f9e8d7c-6b5a-4938-8271-605f4e3d2c1b"},
	}
	assert "203.0.113.9" not in json.dumps(request)


def test_a_call_that_answers_5xx_failed_with_its_error_and_a_4xx_did_not():
	(crashed, unavailable, refused) = (
		_spans(request)[0]
		for request in convert(
			[
				_call(request={"status_code": 500}, exception="frappe.exceptions.ValidationError"),
				_call(request={"status_code": 503}, uuid="1f9e8d7c-6b5a-4938-8271-605f4e3d2c1b"),
				_call(request={"status_code": 403}, uuid="2f9e8d7c-6b5a-4938-8271-605f4e3d2c1b"),
			],
			RESOURCE,
			listed=(),
		)
	)

	assert crashed["status"] == {"code": 2}
	assert _attributes(crashed)["error.type"] == {"stringValue": "frappe.exceptions.ValidationError"}
	# With no error class, OpenTelemetry's `error.type` is the status code.
	assert unavailable["status"] == {"code": 2}
	assert _attributes(unavailable)["error.type"] == {"stringValue": "503"}
	assert refused["status"] == {}
	assert "error.type" not in _attributes(refused)


@pytest.mark.parametrize(
	("request_part", "changes", "listed"),
	[
		# Paths that can hold a document's name (a User's name is an email) are never kept.
		({"path": "/api/resource/User/someone@example.com"}, {}, ()),
		({"path": "/api/v2/document/User/someone"}, {}, ()),
		({"path": "/app/user"}, {}, ()),
		({"path": "/api/method/acme_custom.api.orders/someone"}, {}, ()),
		({"path": "/api/method/" + "a" * 129}, {}, ()),
		# A probe of a method that does not exist.
		({"status_code": 404}, {}, ()),
		# A Desk click, or a line written before the sign-in kind was added.
		({}, {"hub_core_auth": "session"}, ()),
		({}, {"hub_core_auth": None}, ()),
		# A Desk click on a method no app lists.
		({}, {"hub_core_auth": "session"}, ("acme_custom.reports.",)),
	],
)
def test_a_request_line_is_not_kept_off_an_api_method_path_on_a_404_or_from_a_desk_session(
	request_part, changes, listed
):
	assert list(convert([_call(request=request_part, **changes)], RESOURCE, listed=listed)) == []


@pytest.mark.parametrize(
	("request_part", "changes", "listed"),
	[
		({"path": "/api/v2/method/acme_custom.api.orders"}, {"hub_core_auth": "bearer"}, ()),
		({"method": "GET"}, {"hub_core_auth": "basic"}, ()),
		({"status_code": 403}, {"hub_core_auth": "guest"}, ()),
		# A Desk click on a method an app lists, by its full name or a prefix.
		({}, {"hub_core_auth": "session"}, ("acme_custom.api.orders",)),
		({}, {"hub_core_auth": "session"}, ("acme_custom.api.",)),
		# A Desk click on a method that recorded an item.
		(
			{},
			{
				"hub_core_auth": "session",
				"hub_core_items": [
					{"name": "acme_custom.orders.order", "start": 1, "end": 2, "status": "OK"}
				],
			},
			(),
		),
	],
)
def test_a_call_from_outside_the_desk_one_with_items_or_of_a_listed_method_is_kept(
	request_part, changes, listed
):
	assert len(list(convert([_call(request=request_part, **changes)], RESOURCE, listed=listed))) == 1


def test_a_call_that_sends_a_job_runs_uuid_as_its_request_id_takes_neither_its_ids_nor_its_place():
	# The framework takes the caller's `X-Frappe-Request-Id` as the line's uuid.
	spoofed = _call(uuid=UUID)

	requests = list(
		convert([_line(), spoofed, spoofed.replace("22:00:00.25", "22:00:01.25")], RESOURCE, listed=())
	)
	run, call, later_call = (_spans(request)[0] for request in requests)

	assert run["traceId"] == "5b1c3e0a9f2d4c6b8a1e2f3d4c5b6a7e"
	assert len({run["traceId"], call["traceId"], later_call["traceId"]}) == 3
	assert len({run["spanId"], call["spanId"], later_call["spanId"]}) == 3
	assert UUID.replace("-", "") not in {call["traceId"], later_call["traceId"]}
	assert _attributes(call)["hub_core.request_id"] == {"stringValue": UUID}


def test_a_request_id_not_of_the_frameworks_form_is_not_kept():
	(request,) = convert([_call(uuid="not a request id")], RESOURCE, listed=())

	assert "hub_core.request_id" not in _attributes(_spans(request)[0])


def test_each_item_of_a_call_is_a_child_span_of_the_call():
	items = [
		{
			"name": "acme_custom.orders.order",
			"start": 1796248800300000000,
			"end": 1796248800600000000,
			"status": "OK",
			"attributes": {"acme.orders.outcome": "created"},
		}
	]
	(request,) = convert([_call(hub_core_items=items)], RESOURCE, listed=())
	call, item = _spans(request)

	assert item["parentSpanId"] == call["spanId"] and item["traceId"] == call["traceId"]
	assert item["kind"] == 1
	assert _attributes(item) == {"acme.orders.outcome": {"stringValue": "created"}}


def test_desk_calls_other_lines_and_a_job_line_written_twice_give_one_request():
	desk_call = _call(request={"method": "GET", "path": "/app"}, hub_core_auth="session")
	lines = [desk_call, "not json", "", '{"transaction_type": "job"}', _line(), _line()]

	requests = list(convert(lines, RESOURCE, listed=()))

	assert len(requests) == 1
	assert "203.0.113.9" not in json.dumps(requests)


def test_an_email_address_in_a_line_never_reaches_the_spans():
	items = [
		{
			"name": "acme_custom.mail.draft_reply",
			"start": 1,
			"end": 2,
			"status": "OK",
			"attributes": {"acme.outcome": "someone@example.com"},
		}
	]

	requests = list(convert([_line(site="someone@example.com", hub_core_items=items)], RESOURCE))

	assert "@" not in json.dumps(requests)


def test_a_job_with_no_dotted_method_name_is_an_unnamed_job():
	(request,) = convert([_line(job={"method": "<lambda> for someone@example.com"})], RESOURCE)

	assert _spans(request)[0]["name"] == "unnamed job"


def test_the_resource_comes_from_opentelemetrys_environment_variables(monkeypatch):
	monkeypatch.setenv(
		"OTEL_RESOURCE_ATTRIBUTES", "service.namespace=acme,deployment.environment.name=prod%20eu"
	)
	monkeypatch.setenv("OTEL_SERVICE_NAME", "")

	(request,) = convert([_line()])
	resource = {
		item["key"]: item["value"]["stringValue"]
		for item in request["resourceSpans"][0]["resource"]["attributes"]
	}

	assert resource["service.namespace"] == "acme"
	assert resource["deployment.environment.name"] == "prod eu"
	assert resource["service.name"] == "hub-erp"


@pytest.mark.parametrize(
	"bad", ['{"transaction_type": "job", "uuid": "x", "timestamp": "yesterday", "job": {}}', "[1, 2]"]
)
def test_a_line_of_the_wrong_shape_is_skipped(bad):
	assert list(convert([bad, _line()], RESOURCE)) == list(convert([_line()], RESOURCE))
