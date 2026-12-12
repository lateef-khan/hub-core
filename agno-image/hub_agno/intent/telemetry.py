"""What one router turn reports: a span with its facts as attributes, and one JSON line on stdout.

The span goes out the way the image's other traces do (`app/main.py`), over OTLP when `OTEL_EXPORTER_OTLP_ENDPOINT` is
set; with no tracer provider the OpenTelemetry API does nothing. The line goes to the container's log, where any log
tool can read it. Both hold a `TurnRecord`: names, scores and seconds, no personal data. docs/agno/router-turns.md says
where to find them.
"""

import logging
import sys

from opentelemetry import trace
from opentelemetry.trace import Span, StatusCode, Tracer

from hub_agno.intent.types.turn_record import TurnRecord

SPAN = "intent_router.turn"

log = logging.getLogger("hub_agno.intent.turns")
log.setLevel(logging.INFO)
log.propagate = False

if not log.handlers:
	log.addHandler(logging.StreamHandler(sys.stdout))


class TurnTelemetry:
	def __init__(self, tracer: Tracer | None = None) -> None:
		self.tracer = tracer or trace.get_tracer("hub_agno.intent")

	def start(self) -> Span:
		"""Start the turn's span. It is not the current span: a step yields while it runs, and a current span would
		not detach where it began."""
		return self.tracer.start_span(SPAN)

	def finish(self, span: Span, record: TurnRecord) -> None:
		"""End the span with the record's attributes, an error status for a failed turn, and write the log line."""
		span.set_attributes(record.attributes())

		if record.is_failed:
			span.set_status(StatusCode.ERROR)

		span.end()
		log.info(record.line())
