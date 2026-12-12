"""What a router turn reports: its span's attributes and its log line, on acme's router. The expected facts come from
the made-up scores and fake ERP of test_router.py, and the seconds from a clock the test sets.
"""

import importlib.util
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from test_router import ASKS, CHAT, OWNER, VOICE, parts, replying, turns

from hub_agno.intent import streaming, telemetry
from hub_agno.intent.telemetry import TurnTelemetry
from hub_agno.intent.types.agent_ask import AgentAsk
from hub_agno.intent.types.agent_reply import AgentReply
from hub_agno.intent.types.turn_record import ATTRIBUTES

NAMES = Path(__file__).parents[3] / "erp-app/hub_erp/hub_erp/traces/names.py"


@dataclass
class Reports:
	telemetry: TurnTelemetry
	exporter: InMemorySpanExporter
	lines: list[str]

	def spans(self) -> list[ReadableSpan]:
		return list(self.exporter.get_finished_spans())

	def logged(self) -> list[dict]:
		return [json.loads(line) for line in self.lines]


class Lines(logging.Handler):
	def __init__(self, lines: list[str]) -> None:
		super().__init__()
		self.lines = lines

	def emit(self, record: logging.LogRecord) -> None:
		self.lines.append(record.getMessage())


@pytest.fixture
def reports(monkeypatch: pytest.MonkeyPatch) -> Iterator[Reports]:
	"""Each turn's span in memory and each log line in a list, with a clock that moves a quarter second at each read."""
	exporter = InMemorySpanExporter()
	provider = TracerProvider()
	provider.add_span_processor(SimpleSpanProcessor(exporter))
	lines: list[str] = []
	handler = Lines(lines)
	reads = iter(range(1000))
	clock = SimpleNamespace(perf_counter=lambda: next(reads) * 0.25)
	monkeypatch.setattr(streaming, "time", clock)
	telemetry.log.addHandler(handler)

	try:
		yield Reports(TurnTelemetry(provider.get_tracer("test")), exporter, lines)
	finally:
		telemetry.log.removeHandler(handler)


def test_a_template_transfer_reports_its_facts_on_its_span_and_in_its_log_line(reports: Reports) -> None:
	turns(parts(telemetry=reports.telemetry), "my machine needs a repair", state=OWNER)

	(span,) = reports.spans()

	assert span.name == "intent_router.turn"
	assert dict(span.attributes) == {
		"hub_core.router.name": "intent-router",
		"hub_core.router.channel": "voice",
		"hub_core.router.intent": "service_repair",
		"hub_core.router.score": 0.97,
		"hub_core.router.route": "answer",
		"hub_core.router.first_turn": True,
		"hub_core.router.transfer.department": "service",
		"hub_core.router.transfer.by": "router",
		"hub_core.router.unclear": False,
		"hub_core.router.first_words_seconds": 0.25,
		"hub_core.router.turn_seconds": 0.5,
	}
	assert reports.logged() == [
		{
			"event": "intent_router_turn",
			"router": "intent-router",
			"channel": "voice",
			"intent": "service_repair",
			"score": 0.97,
			"route": "answer",
			"first_turn": True,
			"transfer_department": "service",
			"transfer_by": "router",
			"unclear": False,
			"error_type": None,
			"first_words_seconds": 0.25,
			"turn_seconds": 0.5,
			"failed": False,
		}
	]


def test_a_transfer_the_agent_chose_says_so(reports: Reports) -> None:
	move = {"action": "transfer", "department": "service", "note": "The belt slips."}
	agent = replying(AgentReply("I am connecting you now.", transfer=move, tools=("transfer",)))

	turns(parts(agent=agent, telemetry=reports.telemetry), "the weather is nice", state=CHAT)

	(span,) = reports.spans()

	assert (
		span.attributes["hub_core.router.route"],
		span.attributes["hub_core.router.transfer.department"],
		span.attributes["hub_core.router.transfer.by"],
		span.attributes["hub_core.router.channel"],
	) == ("agent", "service", "agent", "text")


def test_an_agent_turn_that_only_asks_is_unclear(reports: Reports) -> None:
	turns(parts(agent=replying(AgentReply(ASKS)), telemetry=reports.telemetry), "the weather is nice")

	(span,) = reports.spans()

	assert (span.attributes["hub_core.router.route"], span.attributes["hub_core.router.unclear"]) == (
		"agent",
		True,
	)


def test_only_the_first_turn_of_a_call_is_marked_first(reports: Reports) -> None:
	turns(parts(telemetry=reports.telemetry), "where is my repair", "how much is a drive belt", state=OWNER)

	assert [span.attributes["hub_core.router.first_turn"] for span in reports.spans()] == [True, False]
	assert [line["first_turn"] for line in reports.logged()] == [True, False]


def test_a_failed_agent_turn_is_an_error_span_and_a_failed_line(reports: Reports) -> None:
	async def too_slow(ask: AgentAsk):
		raise TimeoutError("the agent took more than 25 s")
		yield

	turns(parts(agent=too_slow, telemetry=reports.telemetry), "the weather is nice", state=VOICE)

	(span,) = reports.spans()
	(line,) = reports.logged()

	assert span.status.status_code == StatusCode.ERROR
	assert dict(span.attributes) == {
		"hub_core.router.name": "intent-router",
		"hub_core.router.channel": "voice",
		"hub_core.router.intent": "other",
		"hub_core.router.score": 0.98,
		"hub_core.router.first_turn": True,
		"hub_core.router.unclear": False,
		"error.type": "TimeoutError",
		"hub_core.router.turn_seconds": 0.25,
	}
	assert (line["failed"], line["error_type"], line["route"], line["first_words_seconds"]) == (
		True,
		"TimeoutError",
		None,
		None,
	)


def test_every_attribute_is_on_the_erps_outside_trace_allow_list() -> None:
	spec = importlib.util.spec_from_file_location("erp_trace_names", NAMES)
	names = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(names)

	assert set(ATTRIBUTES.values()) <= names.OUTSIDE_ATTRIBUTES
