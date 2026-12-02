# License: MIT

import json
from types import SimpleNamespace

import pytest

from hub_erp.job_events import job_span, privacy, spans


class Refused(Exception):
	pass


@pytest.fixture
def written(tmp_path, monkeypatch):
	"""The spans written under a bench at `tmp_path`, as `{name: span}` in OTLP JSON. The site's apps add the
	allow-list entries in `hooked`."""
	hooked = {"hub_erp.test.draft": ["com.example.outcome", "gen_ai.request.model"]}
	frappe = SimpleNamespace(
		local=SimpleNamespace(site="erp"),
		get_hooks=lambda key: hooked if key == "hub_erp_job_span_attributes" else [],
	)
	monkeypatch.setattr(spans, "frappe", frappe)
	monkeypatch.setattr(privacy, "frappe", frappe)
	monkeypatch.setattr(spans, "get_bench_path", lambda: str(tmp_path))

	def read():
		lines = [
			json.loads(line)
			for path in sorted((tmp_path / "logs" / "job-events").glob("*/*.otlp.jsonl"))
			for line in path.read_text().splitlines()
		]
		found = [
			span
			for line in lines
			for resource in line["resourceSpans"]
			for scope in resource["scopeSpans"]
			for span in scope["spans"]
		]
		return {span["name"]: span for span in found}

	return read


def _attributes(span):
	return {item["key"]: next(iter(item["value"].values())) for item in span.get("attributes", [])}


def test_a_block_that_ends_is_an_ok_span_with_its_allowed_attributes(written):
	with job_span("hub_erp.test.draft", {"com.example.outcome": "drafted"}) as span:
		span.set_attribute("gen_ai.request.model", "a-model")

	drafted = written()["hub_erp.test.draft"]
	assert drafted["status"] == {"code": 1}
	assert _attributes(drafted) == {"com.example.outcome": "drafted", "gen_ai.request.model": "a-model"}


def test_a_block_that_raises_is_an_error_span_with_the_error_type_and_never_the_message(written):
	with pytest.raises(Refused), job_span("hub_erp.test.draft"):
		raise Refused("mail for someone@example.com")

	drafted = written()["hub_erp.test.draft"]
	assert drafted["status"] == {"code": 2}
	assert _attributes(drafted) == {"error.type": f"{__name__}.Refused"}
	assert "someone@example.com" not in json.dumps(drafted)


def test_an_email_address_never_reaches_the_file(written):
	with job_span("hub_erp.test.draft", {"com.example.outcome": "someone@example.com"}) as span:
		span.set_attributes({"com.example.to": "Someone <someone@example.com>"})

	drafted = written()["hub_erp.test.draft"]
	assert "@" not in json.dumps(drafted)
	assert _attributes(drafted) == {}


def test_an_unlisted_key_is_dropped_and_a_long_text_is_cut_to_128_characters(written):
	with job_span("hub_erp.test.draft", {"email.subject": "Order", "com.example.outcome": "x" * 300}):
		pass

	assert _attributes(written()["hub_erp.test.draft"]) == {"com.example.outcome": "x" * 128}


def test_a_span_name_not_on_the_allow_list_is_not_recorded(written):
	with job_span("Reply to someone@example.com"):
		pass

	assert written() == {}


def test_a_job_run_is_a_span_named_by_its_method_and_a_span_inside_it_is_its_child(written):
	spans.start_job_run(method="hub_erp.coverage.restamp_all", kwargs={"customer": "someone@example.com"})
	with job_span("hub_erp.test.draft"):
		pass
	spans.end_job_run(method="hub_erp.coverage.restamp_all", result=None)

	found = written()
	run = found["hub_erp.coverage.restamp_all"]
	assert run["status"] == {"code": 1}
	assert _attributes(run) == {
		"code.function.name": "hub_erp.coverage.restamp_all",
		"com.hubcore.site": "erp",
	}
	assert "parentSpanId" not in run
	assert found["hub_erp.test.draft"]["parentSpanId"] == run["spanId"]
	assert "someone@example.com" not in json.dumps(found)


def test_a_job_run_that_raises_is_an_error_span(written):
	# The framework calls `after_job` in a `finally`, while the job's error is on its way out.
	spans.start_job_run(method="hub_erp.coverage.restamp_all")
	try:
		raise KeyError("someone@example.com")
	except KeyError:
		spans.end_job_run()

	run = written()["hub_erp.coverage.restamp_all"]
	assert run["status"] == {"code": 2}
	assert _attributes(run)["error.type"] == "KeyError"


def test_a_job_with_no_dotted_method_name_is_an_unnamed_job(written):
	spans.start_job_run(method="<lambda> for someone@example.com")
	spans.end_job_run()

	assert list(written()) == ["unnamed job"]


def test_a_span_that_cannot_be_written_does_not_reach_the_job(written, monkeypatch, tmp_path):
	monkeypatch.setattr(spans, "get_bench_path", lambda: str(tmp_path / "missing"))
	(tmp_path / "missing").write_text("a file where the bench should be")

	spans.start_job_run(method="hub_erp.coverage.restamp_all")
	with job_span("hub_erp.test.draft") as span:
		span.set_attribute("com.example.outcome", "drafted")
	spans.end_job_run()


def test_an_app_hook_of_the_wrong_shape_is_ignored(written, monkeypatch):
	monkeypatch.setattr(
		privacy.frappe, "get_hooks", lambda key: {"hub_erp.test.draft": "com.example.outcome"}
	)

	spans.start_job_run(method="hub_erp.coverage.restamp_all")
	spans.end_job_run()

	assert list(written()) == ["hub_erp.coverage.restamp_all"]
