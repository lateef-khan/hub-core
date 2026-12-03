# License: MIT

import json

import pytest

from hub_erp.job_events.convert import convert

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
	assert request["resourceSpans"][0]["scopeSpans"][0]["scope"]["name"] == "hub_erp.job_events"
	# OTLP JSON: a 16-byte trace id and an 8-byte span id in hex, enums as integers, 64-bit integers as strings.
	assert run["traceId"] == "5b1c3e0a9f2d4c6b8a1e2f3d4c5b6a7e"
	assert len(run["spanId"]) == 16 and int(run["spanId"], 16) >= 0
	assert "parentSpanId" not in run
	assert run["name"] == "hub_erp.coverage.restamp_all"
	assert run["kind"] == 1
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


def test_request_lines_other_lines_and_a_job_line_written_twice_give_one_request():
	request_line = json.dumps(
		{
			"transaction_type": "request",
			"uuid": "r1",
			"site": "erp",
			"timestamp": "2026-12-02 22:00:00.000000",
			"request": {"ip": "203.0.113.9", "method": "GET", "path": "/app"},
		}
	)
	lines = [request_line, "not json", "", '{"transaction_type": "job"}', _line(), _line()]

	requests = list(convert(lines, RESOURCE))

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
